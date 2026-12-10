# lakehouse-juro-real

Pipeline medalhão de juro real (Selic × IPCA, SGS do Banco Central) no Databricks.

**A pergunta:** a Selic pagou acima da inflação? Mês a mês, de 2015 a 2025, compara a meta Selic acumulada em 12 meses com o IPCA acumulado nos mesmos 12 meses e calcula o juro real.

**A resposta (lida no banco em 06/12/2026):** em **110 dos 132 meses**, sim. Os 22 meses negativos são seguidos, de 10/2020 a 07/2022, e o pior foi 10/2021 (−6,51% em 12 meses). O melhor foi 06/2023 (10,22%).

**Estado em 06/12/2026:** a extração, a Bronze, a Silver, a Gold e o Job no bundle (`databricks.yml`) estão prontos e provados no workspace.

## Em uma tela

- **Caminho:** API do SGS → landing (a resposta guardada byte a byte) → bronze (Auto Loader) → silver (contrato e `MERGE`) → gold (2 tabelas, uma por pergunta). Tudo roda num Job de 5 tasks, declarado no `databricks.yml`.
- **Conferências:** cada camada confere o que gravou contra a camada de baixo, e o Job fica vermelho se algo não bater. Rodar duas vezes seguidas grava 0 linhas na bronze e mexe em 0 na silver.
- **Siglas:** C1–C6 são as conferências da Bronze; R1–R4, as regras de qualidade da Silver; V1–V5, as conferências da Silver; G1–G2, as guardas da conversão; GC1–GC6, as conferências da Gold. As decisões (D, SV, GD, JD) estão nas specs.

## Fonte e licença

| Série | Código SGS | O que é | Periodicidade | Licença |
|---|---|---|---|---|
| `selic_meta` | 432 | meta Selic definida pelo Copom, % ao ano | diária | Open Data Commons Open Database License (ODbL), no [portal de dados abertos do Banco Central](https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom) |
| `ipca` | 433 | IPCA, variação % mensal | mensal | não declarada no portal do Banco Central; o dado original é do IBGE, e o SGS só republica |

- **API:** `https://api.bcb.gov.br/dados/serie/bcdata.sgs.<codigo>/dados?formato=json&dataInicial=dd/MM/aaaa&dataFinal=dd/MM/aaaa`, sem chave.
- **Dados:** este repositório não publica nenhum dado da fonte. Os dados ficam nos volumes do Databricks.
- **Licença medida em 05/12/2026.**

## Camadas

```
SGS (API) ──► landing ──► bronze ──► silver ──► gold
```

| Camada | Onde | Estado | Grão |
|---|---|---|---|
| landing | `/Volumes/juro_real/bronze/landing/sgs/<serie>/ano=AAAA/dados.json` | pronta | 1 arquivo = a resposta da API para uma série e um ano, byte a byte |
| bronze | `juro_real.bronze.selic_meta_raw`, `juro_real.bronze.ipca_raw` | pronta | 1 linha = 1 registro da fonte (`data`, `valor`), sem nenhum valor alterado |
| silver | `juro_real.silver.selic_meta`, `juro_real.silver.ipca` | pronta | 1 linha = 1 dia (Selic) ou 1 mês (IPCA), com tipo, chave e comentários |
| gold | `juro_real.gold.juro_real_mensal`, `juro_real.gold.juro_real_anual` | pronta | 1 linha = 1 mês (janela de 12 meses) ou 1 ano civil |

O desenho das camadas e o porquê de cada uma estão no [ARQUITETURA.md](ARQUITETURA.md). As decisões, com o número medido que motivou cada uma, estão em [specs/bronze.md](specs/bronze.md), [specs/silver.md](specs/silver.md) e [specs/gold.md](specs/gold.md).

## Decisões da Bronze

| Decisão | Escolha | Motivo (medido) |
|---|---|---|
| Fatia | um pedido e um arquivo por série e ano | uma janela diária de mais de 10 anos dá HTTP 406 |
| Ano que falha | um 404, ou uma contagem diferente do calendário (365/366 na Selic, 12 no IPCA), falha só aquele ano, sem gravar | o SGS não tem endpoint de contagem; os 22 pedidos de 2015–2025 deram exatamente o calendário |
| Grão | 1 linha = 1 registro, uma exceção declarada à regra "o grão é o da entrega" | o leitor JSON abre a lista em uma linha por item sem alterar nada (371 linhas em 3 arquivos de teste) |
| Ano | na pasta (`ano=AAAA/`) | com o ano no nome do arquivo, a coluna `ano` vinha nula, sem erro nem aviso |
| Chave | não há chave na Bronze: ela promete fidelidade, não unicidade | a chave é da Silver: `data` na Selic e `mes` no IPCA, uma tabela por série |
| Versão | o Auto Loader não relê um arquivo regravado; uma revisão da fonte deixa a C1 vermelha | o SGS não tem campo de atualização |
| Escopo | 2014–2025; ano mínimo por série (Selic 2000, IPCA 1980) | o IPCA acumulado em 12 meses de jan/2015 precisa do IPCA desde fev/2014; a Selic 432 começa em 05/03/1999 (1999 incompleto) |

## Contagens (05/12/2026)

| Tabela | Linhas | Arquivos |
|---|---|---|
| `selic_meta_raw` | 4.383 (9 × 365 + 3 × 366) | 12 |
| `ipca_raw` | 144 (12 × 12) | 12 |
| **Total** | **4.527** | **24** |

Período 2014–2025. As contagens de cada ano foram medidas direto na API em 05/12/2026. Provadas no workspace no mesmo dia: 4.383 + 144 = 4.527 linhas, com C1 a C6 conferidas nas duas séries.

## Como rodar do zero

**1. Git folder.** No workspace, crie um Git folder na sua pasta de usuário com este repositório:

```text
https://github.com/jorgesousaneves/lakehouse-juro-real.git
```

A credencial é um token fine-grained do GitHub, só deste repositório, com permissão **Contents: Read and write**. Ela fica no Databricks, nunca no repositório.

**2. Notebook de execução.** Na sua pasta de usuário, **fora** do Git folder (para não virar uma mudança pendente do repositório), crie um notebook com computação serverless. Rode uma célula por vez, e cada `%run` sozinho na célula:

```text
%run ./lakehouse-juro-real/notebooks/bronze_ingestao $serie="selic_meta" $ano_inicio="2014" $ano_fim="2025" $extrair="sim"
```

```text
%run ./lakehouse-juro-real/notebooks/bronze_ingestao $serie="ipca" $ano_inicio="2014" $ano_fim="2025" $extrair="sim"
```

O notebook cria o catálogo `juro_real`, o schema `bronze` e os volumes `landing` e `checkpoints`, se ainda não existirem.

**3. O que esperar.** Cada execução termina com uma linha `OK:`, com o total de linhas e "C1 a C6 conferidas". Se rodar de novo com `$extrair="nao"`, grava 0 linhas (é idempotente).

**4. Recomeçar uma série do zero** (quando uma conferência falha). Apague a tabela **e** o checkpoint da série, e rode de novo com `$extrair="nao"`:

```python
spark.sql("DROP TABLE IF EXISTS juro_real.bronze.<serie>_raw")
dbutils.fs.rm("/Volumes/juro_real/bronze/checkpoints/sgs/<serie>", True)
```

Nunca apague só um dos dois. Só o checkpoint faz o Auto Loader reler e duplicar tudo (C1 e C3 vermelhas). Só a tabela faz ela voltar vazia (C1, C2 e C3 vermelhas).

**5. Silver.** Depois das duas Bronzes, no mesmo notebook de execução, uma célula para cada série:

```text
%run ./lakehouse-juro-real/notebooks/silver_refino $serie="selic_meta"
```

```text
%run ./lakehouse-juro-real/notebooks/silver_refino $serie="ipca"
```

O notebook verifica a Bronze inteira antes de criar o schema `silver` e a tabela. Cada execução termina com `OK: juro_real.silver.<serie> com N linhas (...); X inseridas e Y atualizadas; V1 a V5 conferidas`. Rodando de novo, sai `0 inseridas e 0 atualizadas` (é idempotente).

**6. Recomeçar a Silver de uma série** (quando uma conferência V falha). A Silver não tem checkpoint: a memória dela é a própria tabela. Apague a tabela e rode de novo:

```python
spark.sql("DROP TABLE IF EXISTS juro_real.silver.<serie>")
```

O histórico do Change Data Feed daquela tabela se perde junto.

**7. Gold.** Depois das duas Silvers: no Git folder, faça o Pull, abra `notebooks/gold_juro_real`, ligue o serverless e rode tudo (**Run all**). Não há parâmetro, e rodar o notebook não muda o arquivo do repositório. O notebook confere a Silver antes de criar o schema `gold`, recria as duas tabelas e termina com uma linha `OK: juro_real.gold.juro_real_mensal com N meses (...), X com juro real positivo; juro_real.gold.juro_real_anual com M anos (...); GC1 a GC6 conferidas`. Rodando de novo, as tabelas são recriadas com o mesmo conteúdo.

A Gold não tem memória à parte: para recomeçar, basta rodar de novo. Ela é recriada inteira a cada execução.

**8. Depois da primeira carga, pelo Job.** Os passos 2 a 7 são a primeira carga, à mão. Daí em diante, o pipeline inteiro roda pelo Job, descrito na seção "Job" abaixo.

## Job

O pipeline inteiro é um Job, declarado no [databricks.yml](databricks.yml) na raiz do repositório e publicado pela CLI. As decisões e os runs estão em [specs/job.md](specs/job.md).

| Task | Notebook | Parâmetro da task | Depende de |
|---|---|---|---|
| `bronze_selic_meta` | `notebooks/bronze_ingestao.py` | `serie = selic_meta` | — |
| `bronze_ipca` | `notebooks/bronze_ingestao.py` | `serie = ipca` | — |
| `silver_selic_meta` | `notebooks/silver_refino.py` | `serie = selic_meta` | `bronze_selic_meta` |
| `silver_ipca` | `notebooks/silver_refino.py` | `serie = ipca` | `bronze_ipca` |
| `gold` | `notebooks/gold_juro_real.sql` | — | `silver_selic_meta` e `silver_ipca` |

**Parâmetros: onde mora cada um.** O que muda entre as tasks fica na task; o que muda entre as execuções fica no Job.

| Parâmetro | Onde | Valor | Por quê |
|---|---|---|---|
| `serie` | em cada task (`base_parameters`) | `selic_meta` ou `ipca` | no Job, ele venceria o da task, e as duas séries carregariam a mesma |
| `ano_inicio`, `ano_fim` | no Job | `"2014"`, `"2025"` | o período vale igual para todas as tasks |
| `extrair` | no Job | `"nao"` | a landing já tem os 24 arquivos; com `sim`, cada run faria 24 chamadas à API para gravar 0 linhas. O widget tem `sim`, para quem roda a primeira vez à mão |

**Como rodar** (no terminal, na raiz do clone; o endereço do workspace vem do perfil da CLI, nunca do arquivo):

```bash
databricks bundle validate
```

```bash
databricks bundle deploy
```

```bash
databricks bundle run pipeline_juro_real
```

Para trocar um parâmetro sem editar o arquivo, por exemplo quando 2026 fechar:

```bash
databricks bundle run pipeline_juro_real --params ano_fim=2026,extrair=sim
```

Mudou o `databricks.yml` no terminal: commit, push e Pull no Git folder. Para apagar o Job e os arquivos que o bundle publicou (as tabelas ficam): `databricks bundle destroy`.

### Decisões do Job

| Decisão | Escolha | Motivo (medido) |
|---|---|---|
| Paralelismo | as duas Bronzes em paralelo; as duas Silvers em paralelo; a Gold por último | cada Bronze e cada Silver grava na sua tabela; o que não pode é dois `MERGE` na mesma tabela ao mesmo tempo. No run, as Bronzes e as Silvers começaram no mesmo segundo |
| Um run por vez | `max_concurrent_runs: 1` | um run novo não começa por cima de outro; no modo `development`, o 2º espera na fila |
| Agendamento | nenhum; roda quando eu mando | a Bronze só aceita anos fechados, e o Job passa `ano_fim = 2025`: rodando sozinho, recalcularia o mesmo resultado |
| Repetição automática | desligada nas 5 tasks (`disable_auto_optimization: true`) | no run de prova, o serverless repetiu cada Bronze sem nenhum retry no arquivo. Uma 2ª tentativa pode esconder uma falha: se a V3 da Silver falhar depois do `MERGE`, a 2ª tentativa acha 0 e 0 e termina verde |
| Computação | serverless em todas, sem cluster nem warehouse | o notebook `.sql` da Gold rodou no serverless no 1º run |
| Aviso de falha | nenhum e-mail | os runs são manuais, e o terminal mostra o resultado |

### Runs provados (06/12/2026)

| Run | Resultado | No banco depois |
|---|---|---|
| 1º e 2º, padrões do Job | 5 tasks verdes | Bronze 0 linhas novas; cada Silver com um `MERGE` sem mudança (0 linhas no registro de mudanças); Gold recriada com 132 meses, 110 positivos e 11 anos |
| de prova, `--params ano_fim=2024` | vermelho de propósito: as duas Bronzes param na pré-condição com `ano fora do período 2014–2024: ano=2025/dados.json`, e as Silvers e a Gold não rodam | nada gravado. Prova que o parâmetro do Job chega ao notebook e vence o widget |
| 2º de prova, depois de desligar a repetição | vermelho, com uma tentativa só em cada Bronze | nada gravado |
| verde, com a repetição desligada | 5 tasks verdes, uma tentativa cada (o print do formulário) | as mesmas contagens |

No terminal, o `bundle run` mostra o link do run, `RUNNING`, `TERMINATED SUCCESS` e um bloco `Output:` vazio para cada task. As linhas `OK:` de cada notebook ficam na página do run.

## Conferências da Bronze

Rodam depois de cada escrita, comparando com a landing relida e com o calendário, nunca com números fixos. Qualquer falha deixa a execução vermelha.

| | Confere |
|---|---|
| C1 | as linhas `(data, valor)` da tabela = os registros do arquivo, em número e em conteúdo |
| C2 | os arquivos na tabela = os arquivos na landing |
| C3 | as linhas por arquivo = os dias do calendário |
| C4 | `ano` sem nulo e igual ao ano da `data` |
| C5 | `_rescued_data` vazio (a fonte não mudou de formato) |
| C6 | nenhum `�` em `data` e `valor` |

## Silver

Uma tabela por série, com o tipo certo e uma linha por chave, atualizada por `MERGE`. As decisões e as medições estão em [specs/silver.md](specs/silver.md).

| Tabela | Grão e chave | Colunas |
|---|---|---|
| `juro_real.silver.selic_meta` | 1 linha por dia corrido, inclusive fins de semana e feriados; chave `data` (`selic_meta_pk`) | `data` DATE, `taxa_aa` DECIMAL(5,2) (% ao ano), `ingerido_em` TIMESTAMP (UTC), `fora_da_faixa_medida` BOOLEAN |
| `juro_real.silver.ipca` | 1 linha por mês, sempre no dia 01; chave `mes` (`ipca_pk`) | `mes` DATE, `variacao_mensal` DECIMAL(5,2) (% no mês), `ingerido_em` TIMESTAMP (UTC), `fora_da_faixa_medida` BOOLEAN |

Toda coluna e as duas tabelas têm comentário no catálogo, e o Change Data Feed está ligado desde a criação.

**Mapa Bronze → Silver:**

| Bronze | `selic_meta` | `ipca` |
|---|---|---|
| `data` (texto `dd/MM/aaaa`) | `data` = `to_date(data, 'dd/MM/yyyy')` | `mes` = `to_date(data, 'dd/MM/yyyy')` |
| `valor` (texto) | `taxa_aa` = `CAST(valor AS DECIMAL(5,2))` | `variacao_mensal` = `CAST(valor AS DECIMAL(5,2))` |
| `_ingested_at` | `ingerido_em` | `ingerido_em` |
| (calculada) | `fora_da_faixa_medida`: fora de 2,00 a 15,00 | `fora_da_faixa_medida`: fora de −0,68 a 1,62 |
| `ano`, `_source_file`, `_rescued_data` | ficam só na Bronze | ficam só na Bronze |

### Decisões da Silver

| Decisão | Escolha | Motivo (medido) |
|---|---|---|
| Forma | uma tabela por série, um notebook com a série como parâmetro | são conceitos diferentes (taxa diária em % ao ano × variação mensal em %); uma tabela só poria duas unidades na mesma coluna |
| Tipo do valor | DECIMAL(5,2), com a guarda G1: o valor convertido volta a texto igual ao da Bronze | todos os valores têm 2 casas; o `CAST` arredonda em silêncio (`'14.2575'` vira 14.26); a ida e volta difere em 0 das 4.527 linhas |
| Conversão | modo ANSI ligado: um texto inválido para a execução | sem o ANSI, `'abc'` viraria nulo, igual a um nulo verdadeiro |
| Versão | `MERGE` pela chave; só atualiza quando o `_ingested_at` é mais novo **e** o valor mudou (exceção declarada à regra do curso) | o SGS não tem campo de atualização; sem a condição do valor, recomeçar a Bronze marcaria as 4.383 linhas da Selic como atualizadas |
| Escopo | todas as linhas da Bronze; nada é apagado nem preenchido | nenhuma linha está fora do assunto; juntar as séries e calcular o juro real é trabalho da Gold |
| Ordem | verifica tudo sobre a Bronze antes de criar o schema e a tabela | uma Bronze quebrada na 1ª execução não deixa uma tabela vazia para trás |

### Regras de qualidade

| | Regra | Ação | Em 05/12/2026 |
|---|---|---|---|
| R1 | a chave sem nulo e sem repetição | falha a execução, antes do `MERGE` | 0 |
| R2 | a chave não está no futuro (dia em UTC) | falha a execução, antes do `MERGE` | 0 |
| R3 | o `mes` do IPCA é sempre o dia 01 (a Gold junta as séries pelo mês) | falha a execução, antes do `MERGE` | 0 |
| R4 | o valor dentro da faixa medida em 2014–2025 (Selic 2,00 a 15,00; IPCA −0,68 a 1,62) | marca `fora_da_faixa_medida` e avisa; a execução fica verde, e a Gold não filtra | 0 |

Não existe a regra "valor ≥ 0": ela jogaria fora os 12 meses de deflação do IPCA.

### Conferências da Silver

Antes de gravar, as guardas: **G1**, a ida e volta do valor sem diferença, e **G2**, nenhum nulo depois da conversão. Depois do `MERGE`, as conferências comparam a Silver com a Bronze recalculada (a mesma versão lida no começo), nunca com números fixos. Qualquer falha deixa a execução vermelha.

| | Confere |
|---|---|
| V1 | linhas da Bronze = linhas da origem do `MERGE` = linhas da Silver = chaves distintas |
| V2 | o conteúdo `(chave, valor, fora_da_faixa_medida)` da Silver = o da Bronze convertida, nos dois sentidos |
| V3 | inseridas e atualizadas pelo `MERGE` = as esperadas, calculadas antes dele |
| V4 | no catálogo: tipos, `NOT NULL`, chave primária e o texto de todos os comentários iguais ao contrato |
| V5 | o Change Data Feed ligado |

### Contagens da Silver (05/12/2026)

| Tabela | Linhas | Período | 1ª execução | 2ª execução |
|---|---|---|---|---|
| `selic_meta` | 4.383 | 01/01/2014 a 31/12/2025 | 4.383 inseridas, 0 atualizadas | 0 e 0 |
| `ipca` | 144 | 01/01/2014 a 01/12/2025 | 144 inseridas, 0 atualizadas | 0 e 0 |
| **Total** | **4.527** | | | |

Igual à Bronze. A 2ª execução cria uma versão `MERGE` com 0 e 0 no histórico da tabela, e o registro de mudanças não ganha nenhuma linha.

## Gold

Uma tabela por pergunta, lida só da Silver e recriada a cada execução (`CREATE OR REPLACE TABLE ... AS SELECT`). A regra de negócio mora só em SQL, no notebook `notebooks/gold_juro_real.sql`, numa view temporária `calculo_mensal` usada pelas duas tabelas. As decisões e as medições estão em [specs/gold.md](specs/gold.md).

| Tabela | Pergunta | Grão | Colunas |
|---|---|---|---|
| `juro_real.gold.juro_real_mensal` | mês a mês, a Selic dos últimos 12 meses pagou acima da inflação dos mesmos 12 meses? | 1 linha por mês (`mes` no dia 01), de 01/2015 ao último mês completo na Silver | `mes` DATE, `selic_12m_pct`, `ipca_12m_pct` e `juro_real_12m_pct` DECIMAL(8,4) (em %), `juro_real_positivo` BOOLEAN, `tem_valor_fora_da_faixa` BOOLEAN |
| `juro_real.gold.juro_real_anual` | em cada ano, a Selic pagou acima da inflação, e em quantos meses? | 1 linha por ano civil, de 2015 ao último ano com dezembro na mensal | `ano` INT, `selic_ano_pct`, `ipca_ano_pct` e `juro_real_ano_pct` DECIMAL(8,4) (em %), `meses_juro_real_positivo` INT |

Toda coluna e as duas tabelas têm comentário no catálogo, com a unidade e a janela de cada número.

### Decisões da Gold

| Decisão | Escolha | Motivo (medido) |
|---|---|---|
| Selic do mês | a meta acumulada dia a dia nos mesmos 12 meses da janela do IPCA | com a meta do fim do mês, seriam 112 meses positivos, e não 110: o sinal muda em 8 meses (07–09/2020, 02–03/2022 e 05–07/2022) |
| Fórmula | Fisher: (1 + Selic) / (1 + IPCA) − 1, antes de arredondar | a subtração simples erra até 0,49 p.p. |
| Composição | cada dia vale (1 + taxa/100) elevado a 1/dias do ano (365 ou 366) | um ano inteiro com a taxa constante dá exatamente a taxa; contra 1/365 fixo, a diferença é de até 0,04 p.p., sem mudar nenhum sinal |
| Tipo | DECIMAL(8,4), em % | 4 casas deixam as conferências compararem exato; a tela arredonda |
| Positivo | `juro_real_positivo` sai da coluna já arredondada | bate com o número que quem lê vê; o menor juro real em módulo é 0,4475%, então as duas bases dão 110 |
| Anual | a linha do ano é a linha de dezembro da mensal, mais os meses positivos do ano | a janela de dezembro é o ano fechado |
| Marca da R4 | `tem_valor_fora_da_faixa` mostra a marca da Silver na janela, sem filtrar | um extremo novo pode ser real; hoje, 0 meses marcados |
| Período | de 01/2015, fixo, ao último mês com a janela completa na Silver | quando a Silver ganhar 2026, a Gold cresce sem mudar o SQL |
| Comentários de coluna | `CREATE OR REPLACE TABLE ... COMMENT ... AS SELECT` e, na célula seguinte, um `ALTER TABLE ... ALTER COLUMN` com todas as colunas | o `CREATE OR REPLACE ... AS SELECT` não aceita lista de colunas (`PARSE_SYNTAX_ERROR` sem tipo; "Schema may not be specified in a RTAS" com tipo) |
| ANSI | ligado no topo do notebook | sem ele, um `CAST` que estoura vira nulo, e um nulo não conta como diferença numa conferência |

### Conferências da Gold

Rodam num `SELECT` só, depois das duas tabelas, comparando com a Silver recalculada ou com a outra Gold, nunca com números fixos. Todas as falhas aparecem juntas numa mensagem, e qualquer falha deixa a execução vermelha.

| | Confere |
|---|---|
| GC1 | a mensal tem um mês por linha = os meses do IPCA na Silver no período; a anual, um ano por linha = os anos com dezembro na mensal. **A soma contra a Silver:** os meses cobertos pela anual (12 por ano) = os meses do IPCA na Silver nesses anos, e os dias cobertos = os dias da Selic na Silver nesses anos |
| GC2 | cada janela tem 12 meses de IPCA e todos os dias do calendário na Selic |
| GC3 | cada linha da anual = a linha de dezembro da mensal, nas três taxas |
| GC4 | em cada ano, os meses positivos da anual = os positivos da mensal naquele ano, de 0 a 12 |
| GC5 | em cada mês, a Selic, o IPCA, o juro real e o positivo, recalculados direto da Silver por outro caminho (uma subconsulta por mês, sem a view), = os da mensal |
| GC6 | `tem_valor_fora_da_faixa` recalculado da Silver = o da mensal |

Antes de rodar no workspace, o SQL das conferências foi provado sobre a Silver em cópias quebradas (um mês a mais, uma taxa + 0,0001, uma marca trocada, um ano com a contagem errada): cada conferência ficou vermelha com o erro que devia pegar.

### Contagens da Gold (06/12/2026)

| Ano | Selic no ano (%) | IPCA no ano (%) | Juro real no ano (%) | Meses com juro real positivo |
|---|---|---|---|---|
| 2015 | 13,4702 | 10,6735 | 2,5270 | 12 |
| 2016 | 14,1789 | 6,2881 | 7,4240 | 12 |
| 2017 | 10,1360 | 2,9473 | 6,9828 | 12 |
| 2018 | 6,5807 | 3,7455 | 2,7329 | 12 |
| 2019 | 6,0337 | 4,3060 | 1,6563 | 12 |
| 2020 | 2,8820 | 4,5173 | −1,5646 | 9 |
| 2021 | 4,5147 | 10,0611 | −5,0393 | 0 |
| 2022 | 12,5378 | 5,7848 | 6,3837 | 5 |
| 2023 | 13,2948 | 4,6211 | 8,2906 | 12 |
| 2024 | 10,9394 | 4,8313 | 5,8266 | 12 |
| 2025 | 14,4138 | 4,2644 | 9,7343 | 12 |
| **Total** | | | | **110** |

A mensal tem 132 linhas (01/2015 a 12/2025), 110 com juro real positivo e 0 marcadas; a anual tem 11. Provado em duas execuções seguidas: a 2ª recriou as tabelas com o mesmo conteúdo (comparado com a versão da 1ª: 0 linhas de diferença), e cada execução cria 2 versões em cada tabela no histórico (`CREATE OR REPLACE TABLE AS SELECT` e `CHANGE COLUMNS`).

## Limitações

- **Revisão da fonte:** se o Banco Central revisar um valor de um ano já carregado, a revisão não entra sozinha. A C1 fica vermelha, e a correção é recomeçar a série do zero. Que a meta Selic e o IPCA de anos fechados não são revisados é uma hipótese, porque a API não guarda histórico.
- **Só anos fechados:** o ano corrente é recusado, porque viria incompleto.
- **Landing conferida pelo calendário:** o SGS não declara quantos registros tem, então o esperado é uma regra minha (365/366 dias na Selic, 12 meses no IPCA), e não um número da fonte.
- **A Silver relê a Bronze inteira:** o `MERGE` grava só o que mudou, mas a leitura e a deduplicação reprocessam todos os anos a cada execução. O custo cresce com o tempo; o certo é ler só o que entrou desde a última carga.
- **`extrair = sim` baixa todos os anos:** são 24 chamadas, quando só um ano novo muda. O certo é extrair só os anos ainda não carregados.
- **Gravação não atômica na landing:** uma queda no meio deixa um arquivo truncado. As conferências pegam, mas o conserto é manual.
- **Licença do IPCA:** não declarada no portal do Banco Central.
- **A Silver não apaga:** uma data que some da Bronze (por exemplo, numa Bronze recomeçada com um período menor) fica na Silver. A V1 e a V2 ficam vermelhas, e a correção é recomeçar a Silver.
- **Faixa da R4 fixa:** foi medida em 2014–2025, e um extremo novo só gera um aviso (a meta Selic chegou a 26,50 em 31/05/2003). Quando um extremo real aparecer, a faixa é revista na spec, e a Silver é recomeçada.
- **Recomeçar a Silver apaga o histórico do Change Data Feed** daquela tabela. Ele se refaz a partir da Bronze, mas as revisões antigas deixam de aparecer.
- **A Selic da Gold é uma aproximação:** usa a meta (SGS 432), e não a Selic efetiva (SGS 11), e compõe por dia corrido, e não pelos 252 dias úteis do Banco Central. O número fica um pouco acima da Selic efetiva publicada. Para a pergunta "quanto rendeu um investimento na Selic", a fonte teria de mudar.
- **`meses_juro_real_positivo` olha para trás:** cada mês da anual conta a janela dos 12 meses anteriores, que entra no ano anterior. Não é "o mês em que a Selic do mês ganhou do IPCA do mês".
- **A Gold é gravada antes de ser conferida:** se uma conferência falhar, as tabelas já foram recriadas, e o consumo pode ler o número errado até a correção. Entre o `CREATE OR REPLACE` e o `ALTER`, a tabela fica um instante sem comentários de coluna.
- **Arredondamento na GC5:** num mês novo, a soma em outra ordem pode cair na fronteira de um arredondamento e diferir na 4ª casa. Se isso acontecer, a decisão volta para a spec (uma tolerância de 0,0001 seria uma exceção declarada).
- **O Job não foi provado do zero:** os runs provados partiram das tabelas já carregadas. Construir tudo a partir da landing foi provado camada a camada, à mão, e não pelo Job (seria destrutivo: apaga as tabelas, os checkpoints e o histórico do Change Data Feed da Silver).
- **Sem repetição automática:** uma falha passageira da plataforma, e não do dado, também deixa o run vermelho. A correção é rodar o Job de novo, já que todas as camadas são idempotentes.
- **Sem agendamento:** nada roda sozinho. Um ano novo entra por um run com `--params`.

## Onde a IA errou e como eu descobri

| O que a IA disse ou fez | Como eu descobri |
|---|---|
| Na spec, disse que, com a tabela apagada e o checkpoint mantido, só a C2 ficaria vermelha. Ficam a C1, a C2 e a C3 | a IA que implementou anotou isso como suposição, ao ler o próprio código das conferências |
| A IA que implementou fez a C2 comparar com a lista de anos esperados, e não com a landing listada de novo, como a spec mandava | na leitura do código contra a spec, antes de rodar |
| A IA que implementou escreveu o notebook antes de mostrar as perguntas, contra o que o pedido mandava | na leitura da resposta dela |
| Pôs uma docstring no topo do notebook e um `spark.sql` solto no fim de uma célula. Num notebook, os dois aparecem na saída (o texto cru e `DataFrame[]`) | na saída da execução 0 e da execução 1 |
| Afirmou que uma célula Markdown não aparece na saída. O `%run` exibe a célula formatada | na saída da execução 4 |
| Na spec da Silver, mandou escapar a aspa de um comentário dobrando-a (`''`). No Databricks, `'a''b'` vira `ab`: a aspa some em silêncio. O certo é `\'` | numa medição do `SELECT 'a''b'`, feita na leitura do notebook contra a spec, antes de rodar |
| Repetiu na Silver o erro da Bronze: um `spark.sql(CREATE TABLE ...)` como última expressão de uma célula, que imprime `DataFrame[]` na saída | na saída da 1ª execução da Selic na Silver |
| Na spec da Gold, escreveu "nove anos com 12 meses positivos". São oito (8 × 12 + 9 + 0 + 5 = 110) | conferindo se a soma da tabela fechava em 110 |
| Na spec da Gold, escreveu que o sinal mudava em "8 meses (jul–set/2020 e fev–jul/2022)". Fev–jul são 6 meses, e 3 + 6 = 9. Abril de 2022 não muda | a IA que implementou conferiu a conta; a medição de novo listou os 8 meses |
| Na spec da Gold, supôs que `CREATE OR REPLACE TABLE t (coluna COMMENT '...') AS SELECT` aceitava o comentário de coluna sem o tipo. Não aceita, nem com o tipo | a IA que implementou desconfiou; uma medição numa tabela descartável deu `PARSE_SYNTAX_ERROR` e "Schema may not be specified in a RTAS" |
| Na spec da Gold, a GC5 recalculava da Silver só os 11 dezembros: um erro de janela de janeiro a novembro passaria | a IA que implementou apontou, ao ler a spec antes de escrever |
| Na spec da Gold, a GC4 comparava só o total de meses positivos: dois erros que se compensam (2020 com 10, 2022 com 4) passavam pelas seis conferências | numa cópia quebrada da anual, na leitura do notebook contra a spec, antes de rodar |
| Na spec do Job, os critérios de aceite não pegavam um nome errado em `ano_inicio` ou `ano_fim`: o notebook cairia no padrão do widget, igual ao valor do Job | a IA que implementou apontou; virou o run de prova com `ano_fim=2024` |
| A spec do Job não previa que o serverless repete sozinho uma task que falha | no run de prova, cada Bronze apareceu duas vezes (tentativas 0 e 1) |
| A IA que implementou o Job inseriu o campo novo com uma substituição por regex, que entrou também dentro dos `depends_on` | o `bundle validate` acusou `mapping values are not allowed`; ela mesma refez e contou |
| Usou o `last_altered` do catálogo para saber se a Silver ganhou versão no 1º run, e ele mostrava uma data antiga | o `DESCRIBE HISTORY` mostrou a versão nova, com o `MERGE` daquele run |
