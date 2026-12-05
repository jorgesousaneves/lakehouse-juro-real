# Arquitetura

ELT em camadas (medalhão) no Databricks Free Edition, com computação serverless e Unity Catalog.

```
                     ┌──────────── catálogo juro_real ──────────────────────────────────────────────┐
SGS do Banco Central │  landing (volume)  ──►  bronze (schema)  ──►  silver (schema)  ──►  gold     │
432 Selic meta  ───► │  sgs/selic_meta/       selic_meta_raw        selic_meta             a fazer  │
433 IPCA        ───► │  sgs/ipca/             ipca_raw              ipca                            │
                     └──────────────────────────────────────────────────────────────────────────────┘
```

**Regra geral:** cada camada tem um só trabalho, lê só da camada anterior e nunca escreve na camada de onde lê.

## Nomes

| O quê | Onde |
|---|---|
| catálogo (o projeto) | `juro_real` |
| schema (a camada) | `bronze` e `silver`; depois `gold` |
| volume de arquivos | `juro_real.bronze.landing` |
| volume da memória do Auto Loader | `juro_real.bronze.checkpoints` |
| arquivo da landing | `/Volumes/juro_real/bronze/landing/sgs/<serie>/ano=AAAA/dados.json` |
| checkpoint (um por série) | `/Volumes/juro_real/bronze/checkpoints/sgs/<serie>` |
| tabela da Bronze | `juro_real.bronze.<serie>_raw` |
| notebook da Bronze | `notebooks/bronze_ingestao.py` |
| tabela da Silver (uma por série) | `juro_real.silver.<serie>` (`selic_meta`, `ipca`) |
| notebook da Silver | `notebooks/silver_refino.py` |

Em cada notebook, o que muda entre as séries fica num dicionário `SERIES` no topo: na Bronze, o código SGS, a periodicidade e o ano mínimo; na Silver, os nomes das colunas, a faixa da R4 e os comentários. Uma série nova é uma entrada nova nesse dicionário, e não uma cópia do notebook.

## Landing: guardar antes de entender

- **O que garante:** o que a fonte disse naquele dia, **byte a byte**.
- **Como:** um pedido por série e ano (janela de 01/01 a 31/12, com as duas pontas inclusivas). Antes de gravar, confere o calendário: 365 ou 366 registros na Selic, 12 no IPCA, sem data repetida e sem data fora do ano. Um ano que falha não é gravado, e os outros seguem.
- **Por quê:** o SGS não tem endpoint de contagem, então o calendário é o "esperado". E com o arquivo guardado, a carga se refaz sem chamar a API de novo (`extrair = nao`).

## Bronze: copiar, não corrigir

- **O que garante:** fidelidade. Nada se perdeu e nenhum valor foi alterado. **Não** promete unicidade.
- **Como:** Auto Loader (`cloudFiles`, JSON, `availableNow`), com um checkpoint por série. A 2ª execução seguida grava 0 linhas.
- **Grão:** 1 linha = 1 registro (`data` e `valor` como texto, igual à fonte). As colunas de auditoria são `_ingested_at`, `_source_file`, `ano` (da pasta) e `_rescued_data`.
- **Pré-condição:** antes de ler, a landing tem de ter exatamente os anos do período, nem mais nem menos.
- **Conferências C1 a C6:** depois de gravar, comparam a tabela com a landing relida e com o calendário. Qualquer falha deixa a execução vermelha.

## Silver: uma linha por registro, um contrato

- **O que garante:** dado tipado e confiável, uma linha por chave, que se explica sozinho no catálogo.
- **Forma:** uma tabela por série, porque são conceitos e unidades diferentes: `silver.selic_meta` (chave `data`, taxa em % ao ano, um dia por linha) e `silver.ipca` (chave `mes`, variação em % no mês, um mês por linha, sempre no dia 01).
- **Contrato:** um `CREATE TABLE` com os tipos decididos (DATE, DECIMAL(5,2), TIMESTAMP, BOOLEAN), todas as colunas `NOT NULL`, a chave primária `<serie>_pk`, um comentário em cada coluna e na tabela, e o Change Data Feed ligado desde a criação.
- **Como, nesta ordem:**
  1. lê a Bronze numa versão fixa, anotada no começo;
  2. converte com o modo ANSI ligado: um texto inválido para a execução, em vez de virar nulo;
  3. confere a ida e volta do valor (G1) e os nulos (G2), e as regras R1 a R3;
  4. só então cria o schema e a tabela;
  5. faz o `MERGE` pela chave, que só atualiza quando o `_ingested_at` é mais novo **e** o valor mudou. A 2ª execução seguida mexe em 0 linhas.
- **Conferências V1 a V5:** depois do `MERGE`, comparam a Silver com a Bronze recalculada (contagens, conteúdo, o que o `MERGE` fez) e o catálogo com o contrato. Qualquer falha deixa a execução vermelha.
- **Qualidade:** a R4 marca na coluna `fora_da_faixa_medida` um valor fora da faixa medida em 2014–2025 e avisa, sem filtrar. O IPCA tem 12 meses negativos (deflação), então não existe a regra "valor ≥ 0".
- **O que não faz** (é da Gold): juntar as séries, agregar a Selic por mês, acumular o IPCA e calcular o juro real.

## Gold (a fazer)

Uma tabela por pergunta, recriada a cada execução (`CREATE OR REPLACE TABLE`). A primeira deve responder ao juro real mês a mês (a Selic contra o IPCA acumulado em 12 meses).

## Execução

- **Hoje:** por `%run`, de um notebook fora do Git folder (ver o README).
- **Depois:** um Job no bundle (`databricks.yml`). A série fica em cada task; o período e o `extrair = nao` ficam no Job. As duas bronzes rodam em paralelo, com `max_concurrent_runs: 1`. Cada Silver depende da Bronze da mesma série. As duas Silvers podem rodar em paralelo, porque são tabelas diferentes; o que não pode é dois `MERGE` ao mesmo tempo na mesma tabela.
