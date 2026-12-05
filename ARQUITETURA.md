# Arquitetura

ELT em camadas (medalhão) no Databricks Free Edition, com computação serverless e Unity Catalog.

```
                     ┌──────────── catálogo juro_real ─────────────────────────────────────────┐
SGS do Banco Central │  landing (volume)  ──►  bronze (schema)  ──►  silver  ──►  gold          │
432 Selic meta  ───► │  sgs/selic_meta/       selic_meta_raw        a fazer      a fazer        │
433 IPCA        ───► │  sgs/ipca/             ipca_raw                                          │
                     └─────────────────────────────────────────────────────────────────────────┘
```

**Regra geral:** cada camada tem um só trabalho, lê só da camada anterior e nunca escreve na camada de onde lê.

## Nomes

| O quê | Onde |
|---|---|
| catálogo (o projeto) | `juro_real` |
| schema (a camada) | `bronze`; depois `silver` e `gold` |
| volume de arquivos | `juro_real.bronze.landing` |
| volume da memória do Auto Loader | `juro_real.bronze.checkpoints` |
| arquivo da landing | `/Volumes/juro_real/bronze/landing/sgs/<serie>/ano=AAAA/dados.json` |
| checkpoint (um por série) | `/Volumes/juro_real/bronze/checkpoints/sgs/<serie>` |
| tabela da Bronze | `juro_real.bronze.<serie>_raw` |
| notebook da Bronze | `notebooks/bronze_ingestao.py` |

As séries e o que muda entre elas (código SGS, periodicidade, ano mínimo) ficam num dicionário `SERIES` no topo do notebook. Uma série nova é uma entrada nova nesse dicionário, e não uma cópia do notebook.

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

## Silver (a fazer)

Uma linha por `(serie, data)`, com o contrato declarado num `CREATE TABLE`, `MERGE` com condição de versão e comentário em todas as colunas. O que já se sabe para ela:
- a `data` vem como `dd/MM/aaaa` e vira DATE;
- o `valor` vem como texto e vira DECIMAL;
- o IPCA tem valor negativo (deflação; mínimo de −0,68 em 2015–2025), então uma regra "valor ≥ 0" jogaria fora dado bom;
- o SGS não tem campo de atualização, então a versão vai precisar de um critério nosso.

## Gold (a fazer)

Uma tabela por pergunta, recriada a cada execução (`CREATE OR REPLACE TABLE`). A primeira deve responder ao juro real mês a mês (a Selic contra o IPCA acumulado em 12 meses).

## Execução

- **Hoje:** por `%run`, de um notebook fora do Git folder (ver o README).
- **Depois:** um Job no bundle (`databricks.yml`). A série fica em cada task; o período e o `extrair = nao` ficam no Job. As duas bronzes rodam em paralelo, com `max_concurrent_runs: 1`.
