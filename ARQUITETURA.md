# Arquitetura

ELT em camadas (medalhão) no Databricks Free Edition, com computação serverless e Unity Catalog.

```
                     ┌──────────── catálogo juro_real ────────────────────────────────────────────────────────┐
SGS do Banco Central │  landing (volume)  ──►  bronze (schema)  ──►  silver (schema)  ──►  gold (schema)      │
432 Selic meta  ───► │  sgs/selic_meta/       selic_meta_raw        selic_meta  ─┐         juro_real_mensal   │
433 IPCA        ───► │  sgs/ipca/             ipca_raw              ipca        ─┴──►      juro_real_anual    │
                     └────────────────────────────────────────────────────────────────────────────────────────┘
```

**Regra geral:** cada camada tem um só trabalho, lê só da camada anterior e nunca escreve na camada de onde lê.

## Nomes

| O quê | Onde |
|---|---|
| catálogo (o projeto) | `juro_real` |
| schema (a camada) | `bronze`, `silver` e `gold` |
| volume de arquivos | `juro_real.bronze.landing` |
| volume da memória do Auto Loader | `juro_real.bronze.checkpoints` |
| arquivo da landing | `/Volumes/juro_real/bronze/landing/sgs/<serie>/ano=AAAA/dados.json` |
| checkpoint (um por série) | `/Volumes/juro_real/bronze/checkpoints/sgs/<serie>` |
| tabela da Bronze | `juro_real.bronze.<serie>_raw` |
| notebook da Bronze | `notebooks/bronze_ingestao.py` |
| tabela da Silver (uma por série) | `juro_real.silver.<serie>` (`selic_meta`, `ipca`) |
| notebook da Silver | `notebooks/silver_refino.py` |
| tabelas da Gold (uma por pergunta) | `juro_real.gold.juro_real_mensal` e `juro_real.gold.juro_real_anual` |
| definição única do cálculo da Gold | a view temporária `calculo_mensal` |
| notebook da Gold | `notebooks/gold_juro_real.sql` (só SQL, sem parâmetro) |

Em cada notebook, o que muda entre as séries fica num dicionário `SERIES` no topo: na Bronze, o código SGS, a periodicidade e o ano mínimo; na Silver, os nomes das colunas, a faixa da R4 e os comentários. Uma série nova é uma entrada nova nesse dicionário, e não uma cópia do notebook. A Gold não tem dicionário: ela junta as duas séries, e o SQL nomeia cada uma.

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

## Gold: uma tabela por pergunta

- **O que garante:** a resposta pronta de uma pergunta, que a tela só lê, sem calcular nada.
- **Forma:** duas tabelas, cada uma com o grão na primeira frase do comentário:
  - `gold.juro_real_mensal`: 1 linha por mês, com a meta Selic acumulada nos 12 meses que terminam no mês, o IPCA dos mesmos 12 meses e o juro real de Fisher;
  - `gold.juro_real_anual`: 1 linha por ano civil, igual à linha de dezembro da mensal, mais quantos meses do ano tiveram juro real positivo.
- **Como, nesta ordem** (um notebook só de SQL, lido de cima a baixo):
  1. liga o modo ANSI: um `CAST` que estoura para a execução, em vez de virar nulo;
  2. confere que as duas tabelas da Silver existem e têm linhas, antes de criar qualquer coisa;
  3. cria o schema `gold`, se não existir;
  4. define o cálculo uma vez só, na view temporária `calculo_mensal`;
  5. recria cada tabela com `CREATE OR REPLACE TABLE ... AS SELECT` (os dados trocam de uma vez, e a tabela nunca deixa de existir) e, logo depois, comenta as colunas com um `ALTER TABLE`;
  6. roda as conferências e, por último, mostra a linha `OK:` com os números lidos das tabelas.
- **Por que recriar, e não `MERGE`:** a Gold é pequena (132 + 11 linhas) e derivada. Recriada inteira, ela já traz qualquer revisão da Silver, e não guarda memória à parte.
- **Conferências GC1 a GC6:** depois das duas tabelas, num `SELECT` só. Comparam a Gold com a Silver recalculada por outro caminho (contagens, a soma de meses e dias, cada janela completa, cada taxa de cada mês, a marca da R4) e a anual com a mensal (dezembro e os meses positivos, ano a ano). Qualquer falha deixa a execução vermelha.
- **O que não faz:** filtrar os meses marcados pela R4 (só mostra a marca) e formatar para a tela (as taxas ficam com 4 casas, e a tela arredonda).

## Execução: um Job no bundle

O pipeline é o Job `pipeline_juro_real`, declarado no `databricks.yml` (na raiz do repositório) e publicado pela CLI (`bundle validate`, `deploy`, `run`). O Job mora no repositório: cada mudança é um commit, e o modo `development` trava a edição pela interface.

```
bronze_selic_meta ──► silver_selic_meta ──┐
                                          ├──► gold
bronze_ipca       ──► silver_ipca       ──┘
```

- **Ordem e paralelismo:** as duas Bronzes rodam em paralelo, porque cada uma tem tabela e checkpoint próprios. Cada Silver depende só da Bronze da mesma série, e as duas Silvers rodam em paralelo, porque são tabelas diferentes: o que não pode é dois `MERGE` ao mesmo tempo na mesma tabela. A Gold depende das duas Silvers e é a última task. Como a GC1 exige pelo menos 1 linha em cada tabela, uma Gold vazia já deixa o Job vermelho, sem uma task final à parte.
- **Parâmetros:** a série fica em cada task, porque muda entre as tasks. O período (`ano_inicio`, `ano_fim`) e o `extrair = nao` ficam no Job, porque mudam entre as execuções e valem para todas as tasks. O parâmetro do Job vence o da task, que vence o padrão do widget.
- **Um run por vez:** `max_concurrent_runs: 1`; um 2º run pedido no meio espera na fila.
- **Uma falha é uma falha:** a repetição automática do serverless está desligada nas 5 tasks, para que uma conferência vermelha não vire verde numa 2ª tentativa.
- **Computação:** serverless em todas as tasks, inclusive a Gold, que é um notebook só de SQL. Nenhum cluster, warehouse ou endereço de workspace no arquivo.
- **Sem agendamento:** a Bronze só aceita anos fechados. Um ano novo entra por um run com `--params ano_fim=<ano>,extrair=sim`.
- **A primeira carga** foi feita à mão, camada por camada: a Bronze e a Silver por `%run`, a Gold por Run all no Git folder (ver o README). Daí em diante, o pipeline roda pelo Job.
