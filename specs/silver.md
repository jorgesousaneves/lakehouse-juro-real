# Spec da Silver: juro real (SGS do Banco Central)

**Situação em 05/12/2026: implementada e provada no workspace** (execuções 0 a 4, abaixo; notebook `notebooks/silver_refino.py`). As decisões SV1 a SV8 foram tomadas e medidas em 05/12/2026. No mesmo dia, uma revisão corrigiu o texto, mediu no workspace o que era hipótese (a chave primária, o retorno do `MERGE`, o fuso e o ANSI do notebook), pôs a estrutura depois de todas as verificações (a ordem do notebook, na SV2) e tirou o período dos comentários das tabelas. As regras marcadas *herdado do CLAUDE.md* são as práticas da camada Silver, que valem sem rediscussão.

**Revisa a spec da Bronze:** a nota "a chave é `(serie, data)`, e a coluna `serie` é acrescentada pela tradução", em "Fica para a spec da Silver". Pela SV1, são duas tabelas, uma por série. A chave é a data, e não existe a coluna `serie`. O resto daquela seção vale como está.

## Estado inicial e stack

| Item | Estado em 05/12/2026 (medido pela CLI, em somente leitura) |
|---|---|
| Bronze | pronta e provada: `juro_real.bronze.selic_meta_raw` com 4.383 linhas e `juro_real.bronze.ipca_raw` com 144 linhas (2014–2025), C1 a C6 OK |
| Colunas da Bronze | `data` STRING, `valor` STRING, `ano` INT, `_rescued_data` STRING, `_ingested_at` TIMESTAMP, `_source_file` STRING; nenhuma com comentário |
| Schema `juro_real.silver` | ainda não existe (o catálogo tem `bronze`, `default` e `information_schema`); o notebook cria |
| Restrições no catálogo | 0 linhas em `juro_real.information_schema.table_constraints` |
| Fuso | `Etc/UTC` no SQL warehouse (`current_timezone()`) e no serverless de notebook (`spark.sql.session.timeZone`) |
| Modo ANSI | ligado no SQL warehouse (medido pelos erros da SV3) e no serverless de notebook (`spark.sql.ansi.enabled = true`) |
| Chave primária | aceita no Free Edition (medição abaixo) |

- **Ferramentas:** notebook Python em formato source, Spark SQL, Delta, Unity Catalog e serverless.
- **Proibido:**
  - a IA rodar qualquer coisa no workspace real;
  - arquivo de teste dentro do projeto (testes só com uma spec de testes, em `~/projetos/testes/lakehouse-juro-real/`);
  - um número fixo nas conferências (os números ficam nesta spec, com a data);
  - `try_cast`, `try_to_date` ou qualquer conversão que devolva nulo em vez de erro;
  - apagar uma linha da Silver, preencher um nulo, ou ler de outra coisa que não seja a Bronze.

## Nomes

| Nome | Valor |
|---|---|
| Catálogo (declarado uma vez: `CATALOGO`) | `juro_real` |
| Schema de leitura | `juro_real.bronze` |
| Schema desta camada | `juro_real.silver` |
| Tabela de origem | `juro_real.bronze.<serie>_raw` |
| Tabela da Silver | `juro_real.silver.<serie>` (`selic_meta`, `ipca`) |
| Notebook | `notebooks/silver_refino.py` |
| Widget | `serie`, em lista |

O que muda entre as séries fica num dicionário `SERIES`, no topo do notebook:

| `serie` | coluna da chave | coluna do valor | faixa medida (R4) | chave sempre no dia 01 (R3) |
|---|---|---|---|---|
| `selic_meta` | `data` | `taxa_aa` | 2,00 a 15,00 | não |
| `ipca` | `mes` | `variacao_mensal` | −0,68 a 1,62 | sim |

Os comentários da tabela e das colunas também moram em `SERIES`, com o texto da seção "Contrato". Tudo o que é nome de tabela sai de `CATALOGO` e da série.

**Detalhes de `SERIES` (aceitos em 05/12/2026, vindos da sessão de implementação):**
- as chaves de cada série são: a coluna da chave, a coluna do valor, a faixa (mínimo e máximo em texto, como `"2.00"` e `"15.00"`), `chave_dia_01` (sim ou não), o comentário da tabela e o comentário de cada coluna;
- os comentários são copiados literalmente do Contrato;
- no SQL, uma aspa simples dentro de um comentário é escapada com barra invertida (`'` → `\'`), e uma barra invertida vira `\\`. **Corrigido em 05/12/2026** (antes dizia "dobrada", `''`). Medido no mesmo dia no SQL warehouse: `'a''b'` dá `ab`, com tamanho 2: as duas partes são concatenadas, e a aspa some em silêncio; `'a\'b'` dá `a'b`, e `'c\\d'` dá `c\d`. Hoje nenhum comentário tem aspa, e a V4 pegaria um comentário cortado;
- o widget `serie` é uma lista com padrão `selic_meta`, a 1ª entrada de `SERIES`.

**Vocabulário que se digita na Gold:** `data`, `taxa_aa`, `mes`, `variacao_mensal`, `ingerido_em` e `fora_da_faixa_medida`.

## Fontes

- **A única fonte é a Bronze.** Nenhuma chamada à API.
- **A origem dos dados** está em `specs/bronze.md`: o SGS do Banco Central, série 432 (licença ODbL) e série 433 (licença não declarada no portal do BC; o dado original é do IBGE).
- **Medido na Bronze em 05/12/2026, em todas as linhas, pela CLI, em somente leitura:**

| | `selic_meta_raw` | `ipca_raw` |
|---|---|---|
| linhas | 4.383 | 144 |
| `data` fora do formato `dd/MM/aaaa` | 0 | 0 |
| `valor` fora do formato `-?[0-9]{1,3}.[0-9]{2}` | 0 | 0 |
| valor que muda na ida e volta (texto → DECIMAL(5,2) → texto) | 0 | 0 |
| nulos depois da conversão | 0 | 0 |
| datas repetidas | 0 | 0 |
| datas no futuro | 0 | 0 |
| primeira e última data | 01/01/2014 a 31/12/2025 | 01/01/2014 a 01/12/2025 |
| faixa do valor | 2,00 a 15,00 | −0,68 a 1,62 |
| valores negativos | 0 | 12 (deflação) |
| maior salto entre datas seguidas | 1,50 | 1,35 |
| mudanças de valor | 57 | 143 |
| maior intervalo entre datas | 1 dia | 31 dias |
| data fora do dia 01 | — | 0 |
| valores distintos de `_ingested_at` (um por lote do Auto Loader) | 3 | 3 |

## Decisões

### SV1. Uma tabela por série, um notebook só *(decidido em 05/12/2026)*
- **Regra:** `silver_refino` trata **uma série por execução** e grava em `juro_real.silver.<serie>`. As funções são genéricas, e o que muda entre as séries mora em `SERIES`.
- **Motivo:** as duas séries são conceitos diferentes vindos de uma fonte só: uma taxa diária em % ao ano e uma variação mensal em %. A regra do CLAUDE.md "mais de uma fonte vai para a mesma tabela" foi escrita para a mesma coisa vinda de dois lugares, e não se aplica aqui.
- **Critério de aceite:** o notebook não tem nenhum `if serie == ...`. Os nomes de tabela saem só de `CATALOGO` e da série.
- **Limite:** uma série nova é uma entrada nova em `SERIES` e uma tabela nova. Se uma série nova for o mesmo conceito de outra fonte (por exemplo, a Selic de outro provedor), volta a valer a regra da mesma tabela com a chave `(fonte, data)`, e esta decisão é revista.
- **Descartada:** uma tabela só com `(serie, data, valor)`, que misturaria duas unidades numa coluna.

### SV2. Validação e estrutura *(herdado do CLAUDE.md)*
- **Regra:** a primeira célula de código lê o widget `serie` e confere que ele está em `SERIES`. Se não estiver, para com uma linha, antes de criar qualquer coisa.
- **Configuração da sessão, logo depois:** `spark.sql.ansi.enabled = true` e `spark.sql.session.timeZone = UTC`, explícitos.
  - **Motivo:** medido em 05/12/2026, os dois já valem por padrão no warehouse e no serverless de notebook. O notebook liga os dois mesmo assim, para não depender de um padrão que pode mudar: sem o ANSI, um texto inválido vira nulo em vez de erro.
- **Pré-condição** (todos os problemas de uma vez):
  - a tabela da Bronze existe;
  - ela tem pelo menos 1 linha;
  - ela tem as colunas `data`, `valor`, `_ingested_at` e `_source_file`.
- **Estrutura:** `CREATE SCHEMA IF NOT EXISTS juro_real.silver`, e depois o `CREATE TABLE IF NOT EXISTS` do contrato (SV4). Ela só é criada depois de todas as verificações sobre a Bronze (ver a ordem abaixo).
- **Ordem do notebook (decidida em 05/12/2026): verificar tudo, e só depois criar.**
  1. validação do widget (SV2);
  2. configuração da sessão (SV2);
  3. pré-condição da Bronze (SV2), e a versão da Bronze anotada (SV7);
  4. conversão e guardas G1 e G2 (SV3);
  5. regras R1 a R3 (SV6);
  6. origem com o `row_number` (SV7);
  7. estrutura: schema e tabela (SV2 e SV4);
  8. a origem confere com o contrato da tabela (SV4);
  9. o esperado do `MERGE`, e o `MERGE` (SV7);
  10. conferências V1 a V5, o `DESCRIBE HISTORY` e o aviso da R4 (SV8 e SV6).

  **Motivo:** a regra "pré-condição antes de criar qualquer coisa". Com a estrutura antes da conversão, uma Bronze quebrada na 1ª execução deixaria o schema e uma tabela vazia criados.
- **Detalhes (aceitos em 05/12/2026):**
  - a célula Markdown do topo segue o estilo da Bronze (`# MAGIC %md`) e cita SV1 a SV8;
  - "tabela não existe" usa `spark.catalog.tableExists`. Se a tabela não existe, as outras duas condições não são verificadas. Se existe, "tabela vazia" e "faltam colunas" são verificadas juntas, nessa ordem;
  - a versão anotada da Bronze é a maior do `DESCRIBE HISTORY` dela, lida logo depois de `tableExists`. "Tabela vazia" e "faltam colunas" já são verificadas nessa versão, e todas as leituras seguintes (conversão, origem e conferências) usam `VERSION AS OF` dela.
- **Critério de aceite:** com `serie = x`, a execução para com `parâmetros inválidos (1):`, e `juro_real.silver` não é criado. Com a Bronze apagada, ou com uma violação da G1, da G2 ou da R1 a R3 na 1ª execução, a execução para sem criar o schema `juro_real.silver` nem a tabela.
  **Provado em 05/12/2026 (execução 0, por `%run` de um notebook fora do Git folder):** a execução terminou vermelha com `parâmetros inválidos (1):` e `serie inválida: 'x' (esperado: selic_meta ou ipca)`, e as 9 células seguintes foram puladas. Logo depois, `juro_real.information_schema.schemata` listou só `bronze`, `default` e `information_schema`: o schema `silver` não foi criado.

### SV3. Tipos e conversão *(decidido em 05/12/2026)*
- **Regra:**
  - a `data` vira DATE com `to_date(data, 'dd/MM/yyyy')`, com o formato declarado;
  - o `valor` vira **DECIMAL(5,2)**, com `CAST`;
  - o `_ingested_at` vira a coluna `ingerido_em` (TIMESTAMP, UTC), sem conversão.
- **Guardas, antes de gravar** (falham a execução e mostram a contagem e até 5 exemplos):
  - **G1, ida e volta:** `CAST(valor_convertido AS STRING)` é igual ao texto da Bronze em todas as linhas;
  - **G2, nenhum nulo** depois da conversão, na chave e no valor.
- **Motivo (medido em 05/12/2026 no SQL warehouse, pela CLI; nada foi criado):**
  - `CAST('14.2575' AS DECIMAL(5,2))` deu **14.26** e `'-0.685'` deu **-0.69**, sem erro. O arredondamento é silencioso, e a G1 é a guarda;
  - `'1234.50'` deu erro `NUMERIC_VALUE_OUT_OF_RANGE`;
  - `'abc'` deu erro `CAST_INVALID_INPUT`;
  - `to_date('5/3/2020', 'dd/MM/yyyy')` e `to_date('31/02/2020', 'dd/MM/yyyy')` deram erro `CANNOT_PARSE_TIMESTAMP`;
  - nas 4.383 + 144 linhas reais, a ida e volta difere em **0**.
- **Critério de aceite:** nenhuma linha muda na ida e volta, e nenhum nulo aparece depois da conversão (0 e 0 nas duas séries em 05/12/2026).
- **Detalhes (aceitos em 05/12/2026):**
  - a G1 e a G2 rodam como agregações sobre a Bronze convertida. Isso força a conversão em todas as linhas, e um erro do ANSI sobe como o próprio erro do Spark, sem ser interceptado;
  - a mensagem da G2 usa os nomes das colunas **da Bronze** (`data` e `valor`), nas duas séries, porque o nulo nasce lá, e o exemplo aponta o `_source_file` da Bronze;
  - a G1 conta só as linhas com valor convertido não nulo (a nula é da G2, para não contar duas vezes). Os exemplos da G1 saem ordenados pelo `data` e pelo `valor` da Bronze; os da G2 são os `_source_file` distintos das linhas com nulo, até 5. Se a G1 e a G2 falham juntas, as duas linhas aparecem juntas, sem cabeçalho;
  - nas mensagens e nos exemplos, a chave sai como `dd/MM/yyyy` (`date_format`), o valor como o texto do DECIMAL, e a marca como `true` ou `false`.
- **Limites:**
  - um valor com 4 dígitos ou mais antes da vírgula (≥ 1.000) para a execução, porque estoura o DECIMAL(5,2);
  - se a fonte mudar o número de casas, a G1 para a execução, e o tipo é revisto nesta spec.
- **Descartadas:**
  - DECIMAL(9,4): mostra uma precisão que a fonte não tem, e a guarda por texto deixa de funcionar;
  - DECIMAL(5,2) sem guarda: arredonda em silêncio.

### SV4. Contrato: o `CREATE TABLE` *(herdado do CLAUDE.md; nomes decididos em 05/12/2026)*
- **Regra:** o schema é declarado num `CREATE TABLE IF NOT EXISTS` (nunca o palpite da Bronze), com:
  - todas as colunas `NOT NULL`;
  - a chave primária declarada, com nome: `CONSTRAINT selic_meta_pk PRIMARY KEY (data)` na Selic e `CONSTRAINT ipca_pk PRIMARY KEY (mes)` no IPCA (o nome é `<serie>_pk`, a forma medida; decidido em 05/12/2026). Ela documenta, e quem impede a duplicata é o `MERGE`;
  - o Change Data Feed ligado desde a criação: `TBLPROPERTIES (delta.enableChangeDataFeed = true)`;
  - o comentário da tabela e de cada coluna, com o texto da seção "Contrato" abaixo.
- **Nomes (decidido em 05/12/2026): conceito + unidade.** A unidade fica no nome, e na Gold não há duas colunas `valor` no join. Descartados: `data`/`valor` iguais nas duas (a Gold teria de renomear) e o sufixo `_pct` explícito (nomes longos).
- **A origem confere com o contrato:** antes do `MERGE`, as colunas e os tipos da origem são comparados com as colunas da própria tabela, lidas do catálogo. Uma diferença para a execução e lista as duas listas.
- **Critério de aceite (no catálogo, V4):**
  - os tipos da tabela abaixo, conferidos em `information_schema.columns.full_data_type` (`date`, `decimal(5,2)`, `timestamp`, `boolean`). **Não** em `data_type`, que mostra só `DECIMAL`, sem a precisão: uma V4 por `data_type` deixaria passar um DECIMAL(9,4);
  - `is_nullable = 'NO'` em todas as colunas;
  - a chave primária `<serie>_pk` em `information_schema.table_constraints` (`constraint_type = 'PRIMARY KEY'`), na coluna da chave em `information_schema.key_column_usage`;
  - o comentário de cada coluna em `information_schema.columns`, e o da tabela em `information_schema.tables`, **iguais ao texto de `SERIES`** (decidido em 05/12/2026). Assim, um comentário mudado nesta spec deixa a V4 vermelha até a Silver ser recomeçada, como diz o limite abaixo.
- **Comparação da origem com o contrato (passo 8, aceito em 05/12/2026):** lê `information_schema.columns` (`full_data_type`, na ordem de `ordinal_position`) e compara com os `dtypes` da origem, na mesma ordem. As duas listas são impressas em maiúsculas, como no exemplo das Mensagens de falha.
- **Medido em 05/12/2026** (pelo usuário, num notebook à parte, numa tabela inventada `juro_real.medicao.teste` com `DATE NOT NULL`, `DECIMAL(5,2) NOT NULL`, `PRIMARY KEY`, comentários e Change Data Feed, apagada depois; o catálogo foi lido pela CLI, em somente leitura):
  - o Free Edition aceitou o `CREATE TABLE`;
  - `table_constraints` mostrou `teste_pk` / `PRIMARY KEY`, e `key_column_usage` a coluna `data`;
  - `is_nullable = NO` nas duas colunas, e os comentários das colunas e da tabela estavam no catálogo;
  - `data_type` mostrou `DECIMAL`, e `full_data_type` mostrou `decimal(5,2)`.

  Se mesmo assim a execução 1 der erro no `CREATE TABLE`, a IA que implementa não contorna: avisa, e a decisão volta para esta spec.
- **Provado em 05/12/2026 (execuções 1 e 3, lido no catálogo pela CLI, em somente leitura):** nas duas tabelas, `full_data_type` = `date`, `decimal(5,2)`, `timestamp`, `boolean` (o BOOLEAN e o TIMESTAMP ficaram provados aqui), `is_nullable = NO` nas 4 colunas, `selic_meta_pk` em `data` e `ipca_pk` em `mes`, comentário em todas as colunas e nas duas tabelas. O catálogo respondeu logo depois do `CREATE TABLE`, sem atraso: a V4 passou já na 1ª execução de cada série.
- **Limite:** o `CREATE TABLE IF NOT EXISTS` não altera uma tabela que já existe. Uma mudança no contrato desta spec pede recomeçar a Silver (V4 fica vermelha até lá).

#### Contrato

**`juro_real.silver.selic_meta`**

Comentário da tabela:
> Meta Selic definida pelo Copom (SGS 432 do Banco Central), uma linha por dia corrido, inclusive fins de semana e feriados (a série repete a meta vigente). Chave: data. Escopo: todas as linhas da Bronze selic_meta_raw; o período é o que a Bronze carregou (consulte min e max de data). Taxa em % ao ano, como publicada. Não é a Selic efetiva (SGS 11). Para um valor por mês, a Gold decide como agregar. Atualizada por MERGE; o Change Data Feed guarda cada mudança.

| Coluna | Tipo | Comentário |
|---|---|---|
| `data` | DATE NOT NULL | Dia a que a meta se aplica. Vem de `data` da Bronze (texto dd/MM/aaaa), convertida com o formato declarado. Chave da tabela. |
| `taxa_aa` | DECIMAL(5,2) NOT NULL | Meta Selic em % ao ano (15.00 = 15% a.a.), com 2 casas como na fonte. Vem de `valor` da Bronze, sem arredondamento (a execução confere a ida e volta para texto). |
| `ingerido_em` | TIMESTAMP NOT NULL | Quando este valor chegou: o `_ingested_at` da carga da Bronze em que ele apareceu pela primeira vez, em UTC. Uma carga nova da Bronze com o mesmo valor não o muda; só muda quando o valor muda. Não é a data de publicação pelo Banco Central. |
| `fora_da_faixa_medida` | BOOLEAN NOT NULL | true quando `taxa_aa` está fora da faixa vista em 2014–2025 (2,00 a 15,00, medida em 05/12/2026). É uma marca para alguém olhar, e não um erro: a Gold não filtra. |

**`juro_real.silver.ipca`**

Comentário da tabela:
> IPCA, variação % mensal (SGS 433 do Banco Central; o dado original é do IBGE), uma linha por mês. Chave: mes. Escopo: todas as linhas da Bronze ipca_raw; o período é o que a Bronze carregou (consulte min e max de mes). Não é o IPCA acumulado: o acumulado em 12 meses é composto (produto de 1 + variação/100), e é calculado na Gold. Atualizada por MERGE; o Change Data Feed guarda cada mudança.

| Coluna | Tipo | Comentário |
|---|---|---|
| `mes` | DATE NOT NULL | Mês de referência, como o dia 01 do mês. A fonte publica sempre com dia 01, e a regra R3 garante. Vem de `data` da Bronze (texto dd/MM/aaaa). Chave da tabela. |
| `variacao_mensal` | DECIMAL(5,2) NOT NULL | Variação do IPCA no mês, em % (0.56 = 0,56%), com 2 casas como na fonte. Pode ser negativa (deflação: 12 meses em 2014–2025). Vem de `valor` da Bronze, sem arredondamento. |
| `ingerido_em` | TIMESTAMP NOT NULL | Quando este valor chegou: o `_ingested_at` da carga da Bronze em que ele apareceu pela primeira vez, em UTC. Uma carga nova da Bronze com o mesmo valor não o muda; só muda quando o valor muda. Não é a data de publicação pelo Banco Central. |
| `fora_da_faixa_medida` | BOOLEAN NOT NULL | true quando `variacao_mensal` está fora da faixa vista em 2014–2025 (−0,68 a 1,62, medida em 05/12/2026). É uma marca para alguém olhar, e não um erro: a Gold não filtra. |

**Mapa coluna a coluna (Bronze → Silver):**

| Bronze | `selic_meta` | `ipca` |
|---|---|---|
| `data` | `data` = `to_date(data, 'dd/MM/yyyy')` | `mes` = `to_date(data, 'dd/MM/yyyy')` |
| `valor` | `taxa_aa` = `CAST(valor AS DECIMAL(5,2))` | `variacao_mensal` = `CAST(valor AS DECIMAL(5,2))` |
| `_ingested_at` | `ingerido_em` | `ingerido_em` |
| (calculada) | `fora_da_faixa_medida` = `taxa_aa < 2.00 OR taxa_aa > 15.00` | `fora_da_faixa_medida` = `variacao_mensal < -0.68 OR variacao_mensal > 1.62` |
| `ano`, `_source_file`, `_rescued_data` | ficam só na Bronze | ficam só na Bronze |

### SV5. Escopo *(decidido em 05/12/2026)*
- **Linhas:** todas as da Bronze, porque nenhuma está fora do assunto. Nenhuma linha é apagada e nenhum nulo é preenchido. A Silver não tem parâmetro de período: ela segue a Bronze.
- **Colunas:** a chave, o valor, `ingerido_em` e `fora_da_faixa_medida`. `ano`, `_source_file` e `_rescued_data` ficam só na Bronze.
- **O que a Silver não faz** (é da Gold): juntar as séries, agregar a Selic por mês, acumular o IPCA e calcular o juro real.
- **Motivo:** o IPCA acumulado em 12 meses de jan/2015 precisa do IPCA desde fev/2014. Por isso o período da Bronze foi revisado para 2014–2025, e provado no workspace em 05/12/2026: 4.383 + 144 = 4.527 linhas.
- **Critério de aceite:** linhas na Silver = linhas na Bronze, por série (V1): **4.383** e **144** em 05/12/2026.
- **Descartadas:** a Gold começar em dez/2015 (121 meses), e só o IPCA desde 2014 (reabriria a D7 da spec da Bronze, a validação do B2, e a spec do Job).

### SV6. Regras de qualidade *(decidido em 05/12/2026)*

| | Regra | Ação | Hoje (05/12/2026) |
|---|---|---|---|
| R1 | a chave sem nulo e sem repetição, na Bronze convertida | **falhar** | 0 nulos e 0 repetidas nas duas séries |
| R2 | a chave não está no futuro (≤ `current_date()` em UTC) | **falhar** | 0 nas duas séries |
| R3 | a chave é sempre o dia 01, nas séries marcadas em `SERIES` (hoje só o IPCA) | **falhar** | 0 no IPCA |
| R4 | o valor está dentro da faixa medida em 2014–2025, definida em `SERIES` | **marcar e avisar** | 0 nas duas séries |

- **R1 a R3:** rodam antes do `MERGE` e mostram a contagem e até 5 exemplos. Uma violação deixa a execução vermelha, e nada é gravado.
- **R1 e a deduplicação (decidido em 05/12/2026):** uma data repetida na Bronze quer dizer uma Bronze quebrada (a C1 dela também ficaria vermelha), então a R1 falha antes do `MERGE`. O `row_number` da SV7 fica, porque é a regra do curso. Hoje ele não descarta nenhuma linha, e a V1 confere isso (linhas da Bronze = linhas da origem).
- **R3:** a Gold junta as séries pelo mês, e um IPCA fora do dia 01 não acharia par.
- **R4:** a coluna `fora_da_faixa_medida`. A execução fica verde, mas imprime `AVISO R4:` com a contagem e até 5 exemplos. **A Gold não filtra**, porque um extremo novo pode ser real. Medido em 05/12/2026 na API (SGS 432, 01/01/2000 a 31/12/2009, 3.653 registros): a meta Selic chegou a **26,50** em 31/05/2003, e ficou acima de 15,00 em 2.392 desses dias.
- **Motivo:** as faixas, os nulos, as repetições e as datas foram medidos na Bronze (tabela das Fontes). A regra "valor ≥ 0" foi descartada: jogaria fora 12 meses de deflação.
- **Detalhes (aceitos em 05/12/2026):**
  - a R1 conta como "repetidas" as **linhas a mais**: `count(chave) − count(DISTINCT chave)` (as nulas ficam de fora, na parte "nulas"). O exemplo mostra a chave e `(N vezes)`;
  - as três linhas da R1, da R2 e da R3 são impressas antes de uma violação ser levantada;
  - pela ordem do notebook, a G2 já barra uma chave nula antes da R1, então a parte "nulas" da R1 dá 0 na prática. Ela é calculada e impressa mesmo assim;
  - a R2 compara com `current_date()`, com o fuso da sessão em UTC, e o "hoje" da mensagem vem do próprio Spark;
  - numa série sem `chave_dia_01`, a R3 imprime `não se aplica`, sem consulta;
  - a faixa aparece nas mensagens com vírgula decimal (`2,00 a 15,00`), e a `fora_da_faixa_medida` usa os mesmos limites de `SERIES`, como literais decimais no SQL;
  - a linha `R4 fora da faixa medida (...): N` sai sempre, depois do histórico. O `AVISO R4:` sai só quando N > 0, com o plural certo ("1 linha", "N linhas") e até 5 exemplos, depois de `ex.:` e separados por `; `.
- **Limites:**
  - a faixa da R4 é revista nesta spec quando aparecer um extremo real, e então a Silver é recomeçada (o `MERGE` só reescreve uma linha cujo valor mudou, e a V2 pega a marca antiga);
  - a R2 usa o dia em UTC. Brasília está 3 horas atrás: das 21h à meia-noite de Brasília, o UTC já está no dia seguinte, e uma data de amanhã no Brasil passa pela R2. Não afeta o projeto hoje, porque a Bronze só carrega anos fechados.

### SV7. Versão: sempre `MERGE` *(decidido em 05/12/2026; exceção declarada)*
- **Origem:** uma linha por chave, com `row_number() OVER (PARTITION BY <chave> ORDER BY _ingested_at DESC, _source_file DESC, valor DESC) = 1`. O desempate é fixo.
- **`MERGE`:**
```sql
MERGE INTO juro_real.silver.<serie> AS alvo
USING origem
ON alvo.<chave> = origem.<chave>
WHEN MATCHED AND origem.ingerido_em > alvo.ingerido_em
             AND origem.<valor> <> alvo.<valor>
  THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
```
  Sem `WHEN NOT MATCHED BY SOURCE`: nenhuma linha é apagada (decidido em 05/12/2026; ver a V2).
- **Exceção declarada:** a regra do CLAUDE.md não tem a condição `origem.<valor> <> alvo.<valor>`. Aqui tem, porque o SGS não tem campo de atualização, e a revisão é o `_ingested_at`. Depois de recomeçar a Bronze, todas as linhas ganham um `_ingested_at` novo. Sem a condição do valor, as 4.383 linhas seriam marcadas como atualizadas, e o Change Data Feed mostraria mudança onde não houve. Com ela, `ingerido_em` passa a querer dizer "o `_ingested_at` da carga da Bronze em que este valor apareceu pela primeira vez", como dizem os comentários das colunas. A V3 vigia a exceção.
- **Esperado, calculado antes do `MERGE`:**
  - inserir = chaves da origem sem par na Silver;
  - atualizar = chaves com par, valor diferente e `ingerido_em` da origem maior.
- **Detalhes (aceitos em 05/12/2026):**
  - a origem é um DataFrame registrado como view temporária `origem`, para o `MERGE ... USING origem` ficar igual ao texto acima;
  - o esperado (inserir e atualizar) sai de um SQL sobre a origem e a tabela, antes do `MERGE`. O feito sai de `num_inserted_rows` e `num_updated_rows` do retorno do `MERGE`;
  - o desempate `valor DESC` do `row_number` usa o **texto** do `valor` da Bronze.
- **Um escritor por vez:** um `MERGE` por vez na mesma tabela. As duas séries podem rodar em paralelo, porque são tabelas diferentes.
- **A mesma Bronze do começo ao fim:** a origem e as conferências leem a mesma versão da Bronze, anotada no início e impressa. Uma carga da Bronze no meio da execução não muda o que a Silver compara.
- **Critério de aceite:** o 1º `MERGE` insere **4.383** (Selic) e **144** (IPCA) e atualiza 0. O 2º, logo depois, insere 0 e atualiza 0. O 2º **cria uma versão nova** no `DESCRIBE HISTORY`, uma `MERGE` com `numTargetRowsInserted = 0` e `numTargetRowsUpdated = 0`, e o `table_changes` não ganha nenhuma linha. Na Bronze, a 2ª execução não criava versão; aqui cria, e isso é esperado.
  **Provado em 05/12/2026 (Bronze na versão 3 nas duas séries):**

| Execução | Série | Esperado | `MERGE` | `DESCRIBE HISTORY` | `table_changes` | Total |
|---|---|---|---|---|---|---|
| 1 | `selic_meta` | 4.383 / 0 | 4.383 / 0 | v0 `CREATE TABLE`, v1 `MERGE` 4.383 / 0 | v1: 4.383 `insert` | 4.383 linhas, 01/01/2014 a 31/12/2025 |
| 2 | `selic_meta` | 0 / 0 | 0 / 0 | + v2 `MERGE` 0 / 0 | nada novo | 4.383 |
| 3 | `ipca` | 144 / 0 | 144 / 0 | v0 `CREATE TABLE`, v1 `MERGE` 144 / 0 | v1: 144 `insert` | 144 linhas, 01/01/2014 a 01/12/2025 |
| 4 | `ipca` | 0 / 0 | 0 / 0 | + v2 `MERGE` 0 / 0 | nada novo | 144 |

  Nas quatro, G1 e G2 com 0, R1 a R4 com 0, e V1 a V5 conferidas. Total da Silver: 4.383 + 144 = **4.527** linhas, igual à Bronze. Lido no catálogo depois da execução 3: o IPCA vai de −0,68 a 1,62, com 12 meses negativos e 0 fora do dia 01; a Selic, de 2,00 a 15,00.
- **Medido em 05/12/2026** (na mesma tabela inventada da SV4, com o mesmo `MERGE` desta decisão):
  - `spark.sql("MERGE ...").collect()` devolve uma linha com `num_affected_rows`, `num_updated_rows`, `num_deleted_rows` e `num_inserted_rows`;
  - inserir deu 1, 0, 0, 1; repetir sem mudança deu 0, 0, 0, 0; trocar o valor deu 1, 1, 0, 0;
  - o `MERGE` sem mudança criou a versão 2, com `numTargetRowsInserted = 0` e `numTargetRowsUpdated = 0`;
  - o `table_changes` mostrou `insert` na versão 1, `update_preimage` e `update_postimage` na versão 3, e nada da versão 2.

  A V3 usa `num_inserted_rows` e `num_updated_rows`. Se a execução 1 não os devolver, a IA que implementa avisa, em vez de trocar a fonte do número.
- **Descartadas:**
  - só o `_ingested_at`: depois de recomeçar a Bronze, as 4.383 linhas seriam atualizadas;
  - a hora do arquivo: reabriria a Bronze.

### SV8. Conferências, depois da escrita *(herdado do CLAUDE.md)*
- **Regra:** as conferências leem da Silver e comparam com a Bronze recalculada (a versão anotada no início, convertida de novo), nunca com números fixos. Todas rodam, todas as falhas aparecem juntas, e qualquer falha deixa a execução vermelha.

| | Conferência | O que pega |
|---|---|---|
| V1 | linhas da Bronze = linhas da origem (depois do `row_number`) = linhas da Silver = chaves distintas da Silver | linha perdida ou duplicada; o `row_number` descartando o que a R1 deveria ter barrado |
| V2 | o multiconjunto `(chave, valor, fora_da_faixa_medida)` da Silver = o da Bronze convertida e marcada de novo, nos dois sentidos: na Silver e não na Bronze dá 0, e na Bronze e não na Silver dá 0 | data que sumiu da Bronze e ficou na Silver (decidido em 05/12/2026: fica vermelha, e não é apagada); revisão que o `MERGE` não aplicou; marca da R4 de uma faixa antiga |
| V3 | inseridas e atualizadas informadas pelo `MERGE` = as esperadas, calculadas antes (SV7) | a condição de versão aplicando mais ou menos do que devia |
| V4 | no catálogo: colunas, tipos (por `full_data_type`) e `NOT NULL` iguais ao Contrato; a chave primária `<serie>_pk` declarada; o texto do comentário de cada coluna e da tabela igual ao de `SERIES` | contrato que mudou na spec, mas não na tabela (inclusive um comentário) |
| V5 | a propriedade `delta.enableChangeDataFeed` é `true` | tabela criada sem o registro de mudanças |

- **Depois das conferências:** o `DESCRIBE HISTORY` da tabela (versão, operação e as métricas do `MERGE`), e depois o aviso da R4, se houver.
- **Detalhes (aceitos em 05/12/2026):**
  - quando uma conferência falha, o `DESCRIBE HISTORY` e a linha da R4 são impressos **antes** de a falha ser levantada, como na Bronze, para a versão do `MERGE` aparecer também numa execução vermelha;
  - a V2 usa `EXCEPT ALL` nos dois sentidos, sobre `(chave, valor, fora_da_faixa_medida)`. Os exemplos saem nos dois sentidos quando há diferença, ordenados pela chave, no formato `dd/MM/yyyy valor marca`;
  - numa falha, a mensagem da V4 junta só as partes que falharam, separadas por `;`. Para nomes, tipos, `NOT NULL` e comentários diferentes, que o exemplo não mostra, ela usa `colunas diferentes do Contrato:`, `tipos:`, `NOT NULL:` e `comentário diferente do Contrato:`, cada um com o esperado e o achado. O texto de um comentário é cortado em 25 caracteres, seguidos de ` ...`, e os itens de uma mesma parte são separados por `, `. A chave primária é conferida pelo nome (`table_constraints`) e pela coluna (`key_column_usage`, por `ordinal_position`), e o comentário da tabela vem de `information_schema.tables.comment`;
  - o catálogo (`information_schema`) é lido logo depois do `CREATE TABLE` e do `MERGE`, sem espera. Que não há atraso entre a escrita e a leitura do catálogo é um fato a provar na execução 1: se a V4 vier vermelha por atraso, a decisão volta para esta spec;
  - a V5 lê `delta.enableChangeDataFeed` das `properties` do `DESCRIBE DETAIL`. Se a propriedade não existir, a mensagem diz `não definido` no lugar de `false`;
  - o `DESCRIBE HISTORY` imprime todas as versões em ordem crescente: versão, operação, `numTargetRowsInserted` e `numTargetRowsUpdated`. Uma versão sem essas métricas (o `CREATE TABLE`) mostra `-`.
- **Correção de uma falha:** recomeçar a Silver da série. A Silver não tem memória à parte (a memória é a própria tabela), então basta apagar a tabela e rodar de novo:
```python
spark.sql("DROP TABLE IF EXISTS juro_real.silver.<serie>")
```
  Esse comando fica nesta spec, fora do notebook.
- **Custo da correção:** o histórico do Change Data Feed daquela tabela se perde. Ele se refaz a partir da Bronze, mas as revisões antigas deixam de aparecer.

## Rodar de novo

Os números são da Selic com a Bronze de 2014–2025 (4.383 linhas). No IPCA, troque por 144.

| Situação | O que acontece | Critério de aceite |
|---|---|---|
| Nada mudou | a origem é igual à Silver | `MERGE`: 0 inseridas e 0 atualizadas; total 4.383; uma versão `MERGE` nova no `DESCRIBE HISTORY`, com 0 e 0; nenhuma linha nova no `table_changes`; V1–V5 OK |
| A Bronze foi recomeçada com os mesmos valores | todo `_ingested_at` é mais novo, mas nenhum valor mudou | 0 inseridas e 0 atualizadas (a exceção da SV7); `ingerido_em` não muda; V1–V5 OK |
| A fonte revisou um valor (a C1 da Bronze ficou vermelha, e a Bronze foi recomeçada) | aquela chave tem `ingerido_em` mais novo e valor diferente | 0 inseridas e **1 atualizada**; o `table_changes` mostra `update_preimage` e `update_postimage` daquela chave; V1–V5 OK |
| A Bronze ganhou um ano (por exemplo, 2026) | as chaves novas não têm par | 365 inseridas e 0 atualizadas; total 4.748; a R4 pode avisar |
| Uma data sumiu da Bronze (por exemplo, a Bronze recomeçada com um período menor) | o `MERGE` não apaga, e a linha antiga fica na Silver | **V1 e V2 vermelhas**, com a chave que sobra; a correção é a da SV8 |
| A Bronze está duplicada (checkpoint dela apagado; a C1 dela vermelha) | a R1 acha as datas repetidas | **R1 vermelha** antes do `MERGE`; a Silver não muda |
| A execução anterior falhou antes do `MERGE` | nada foi gravado: o `MERGE` é uma transação só | a nova execução termina como a 1ª ou como "nada mudou" |
| A execução anterior falhou nas conferências | a tabela já foi escrita | correção da SV8, e depois 4.383 inseridas, V1–V5 OK |
| A tabela foi apagada (memória do processo apagada) | o `CREATE TABLE` recria, e o `MERGE` insere tudo | 4.383 inseridas e 0 atualizadas; V1–V5 OK |
| Duas execuções ao mesmo tempo | da **mesma** série: impedido pelo `max_concurrent_runs: 1` do Job (à mão, não rode duas); de séries **diferentes**: permitido, porque são tabelas diferentes | com as duas em paralelo: 4.383 + 144 = 4.527 linhas, V1–V5 OK nas duas |

## Como a execução termina

- **Regra:**
  - o sucesso só aparece depois do `MERGE` e de todas as conferências, com números lidos do banco e milhar com ponto;
  - a falha diz o que se esperava e o que se achou, e termina vermelha.
- **Sucesso** (1ª execução, `selic_meta`, Silver vazia):
```
serie=selic_meta

[pré-condição]
OK: juro_real.bronze.selic_meta_raw versão 3, 4.383 linhas

[conversão]
OK: 4.383 linhas convertidas; ida e volta do valor: 0 diferenças; nulos: 0

[regras]
R1 chave nula ou repetida: 0
R2 chave no futuro: 0
R3 chave fora do dia 01: não se aplica
OK: R1 a R3 sem violação

[merge]
esperado: 4.383 inseridas, 0 atualizadas
MERGE:    4.383 inseridas, 0 atualizadas

[conferências]
DESCRIBE HISTORY: versão, operação, inseridas, atualizadas
R4 fora da faixa medida (2,00 a 15,00): 0
OK: juro_real.silver.selic_meta com 4.383 linhas (01/01/2014 a 31/12/2025); 4.383 inseridas e 0 atualizadas; V1 a V5 conferidas
```
- **O que muda entre execuções, declarado:**
  - a versão da Bronze e as versões e horas do `DESCRIBE HISTORY`;
  - na 2ª execução seguida, `esperado: 0 inseridas, 0 atualizadas` e `MERGE: 0 inseridas, 0 atualizadas`, e o `DESCRIBE HISTORY` mostra uma versão `MERGE` a mais, com 0 e 0 (medido em 05/12/2026: um `MERGE` sem mudança cria versão);
  - no IPCA, a R3 mostra `R3 chave fora do dia 01: 0`;
  - com a R4 acionada, uma linha `AVISO R4:` com a contagem e até 5 exemplos, antes da linha `OK:`;
  - a célula Markdown do notebook aparece formatada no topo da saída, como na Bronze; e o Databricks pode exibir uma linha de resumo para cada variável DataFrame de nível de cima. As duas coisas são aceitas.
  - medido nas execuções 1 a 4 (05/12/2026), as linhas de resumo são duas, iguais em toda execução, depois do bloco das regras: `origem:pyspark.sql.connect.dataframe.DataFrame = [<chave>: date, <valor>: decimal(5,2) ... 2 more fields]` e `_criada:pyspark.sql.connect.dataframe.DataFrame`. A `_criada` guarda o resultado do `CREATE TABLE`: sem ela, a célula imprimia `DataFrame[]` (visto na execução 1 da Selic, corrigido no código no mesmo dia). As duas ficam aceitas (decidido em 05/12/2026);
  - Nenhum `ingerido_em` é impresso.
- **Falha**, onde a execução para e fica vermelha:
  1. validação (SV2): nada é criado;
  2. pré-condição (SV2): nada é criado;
  3. conversão (SV3: erro do ANSI, G1 ou G2): nada é criado;
  4. regras (SV6: R1 a R3): nada é criado;
  5. contrato (SV4: a origem difere da tabela): a estrutura já existe, mas nada é gravado;
  6. conferências (SV8): a tabela já foi escrita, e a correção é a da SV8.

  "Nada é criado" vale para a 1ª execução. Numa execução seguinte, o schema e a tabela já existem e não mudam.
- **A linha final (aceito em 05/12/2026):** o período é o menor e o maior valor da chave **na Silver**, em `dd/MM/yyyy`. As inseridas e as atualizadas são as do `MERGE` desta execução.
- **Critério de aceite:** a linha `OK: juro_real.silver` aparece uma vez só, como a última linha, e só quando V1 a V5 passam. Numa execução vermelha, nenhuma linha começa com `OK: juro_real.silver`.

## Mensagens de falha

- **Regras:**
  - cada mensagem diz o esperado e o achado;
  - nenhum valor esperado é fixo no texto: as séries, as colunas e as faixas saem de `SERIES`, e as contagens saem da Bronze recalculada;
  - os exemplos mostram até 5 chaves, no formato da fonte (`dd/MM/aaaa`).
- Os valores dos exemplos abaixo são ilustrativos.

**Validação e pré-condição (SV2):**
```
parâmetros inválidos (1):
  serie inválida: 'x' (esperado: selic_meta ou ipca)

Bronze não está pronta para a Silver (juro_real.bronze.selic_meta_raw):
  tabela não existe
  tabela vazia
  faltam colunas: _ingested_at
```

**Conversão (SV3):** um erro do ANSI aparece como o próprio erro do Spark (`CAST_INVALID_INPUT`, `CANNOT_PARSE_TIMESTAMP` ou `NUMERIC_VALUE_OUT_OF_RANGE`). As guardas:
```
G1 ida e volta: 2 valores mudam ao virar DECIMAL(5,2) (esperado 0); ex.: 05/03/2020 '14.2575' -> 14.26
G2 nulos depois da conversão: 1 em data, 0 em valor (esperado 0 e 0); ex.: linha de _source_file .../ano=2017/dados.json
```

**Regras (SV6):** todas juntas.
```
N regra(s) violada(s) na Silver (juro_real.silver.ipca):
  R1 chave nula ou repetida: 0 nulas, 12 repetidas (esperado 0); ex.: 01/01/2017 (2 vezes)
  R2 chave no futuro (hoje 05/12/2026, UTC): 1 (esperado 0); ex.: 01/01/2027
  R3 chave fora do dia 01: 1 (esperado 0); ex.: 15/03/2020
```

**Contrato (SV4):**
```
a origem não confere com juro_real.silver.selic_meta:
  na tabela: data DATE, taxa_aa DECIMAL(5,2), ingerido_em TIMESTAMP, fora_da_faixa_medida BOOLEAN
  na origem: data DATE, taxa_aa DECIMAL(9,4), ingerido_em TIMESTAMP, fora_da_faixa_medida BOOLEAN
```

**Conferências (SV8):** todas juntas, na ordem V1 a V5.
```
N falha(s) na conferência da Silver (juro_real.silver.selic_meta):
  V1 Bronze 4.382, origem 4.382, Silver 4.383, chaves distintas 4.383 (esperado tudo igual)
  V2 na Silver e não na Bronze: 1 (esperado 0), ex.: 31/12/2013 10.00 false; na Bronze e não na Silver: 0 (esperado 0)
  V3 MERGE inseriu 0 e atualizou 4.383; esperado 0 e 0
  V4 comentário diferente do Contrato: ingerido_em (esperado 'Quando este valor chegou: ...', achado vazio); comentário da tabela: diferente do Contrato; chave primária selic_meta_pk: não declarada
  V5 delta.enableChangeDataFeed = false (esperado true)
```

**Aviso (R4), com a execução verde:**
```
AVISO R4: 1 linha fora da faixa medida (2,00 a 15,00); ex.: 15/03/2026 15.25
```

## Entrega

- A IA que implementa:
  - não acrescenta requisito e pergunta se algo estiver ambíguo;
  - escreve as suposições no fim desta spec;
  - nunca roda nada no workspace real;
  - entrega os comandos que o usuário roda: uma execução e uma segunda, seguida, para cada série.
- Quando uma conferência ou guarda não pega o erro que deveria pegar, ela para e avisa, em vez de ajustar uma à outra. O mesmo vale para as medições da SV4 e da SV7: se a execução 1 as contrariar, a decisão volta para esta spec.
- **Artefatos, na ordem:**
  1. `notebooks/silver_refino.py`, com uma **célula Markdown** no topo citando as decisões SV1 a SV8 (nunca uma docstring);
  2. a seção da Silver no `README.md`: o grão e a chave de cada tabela, o mapa das colunas, as regras R1 a R4, as conferências V1 a V5, como rodar e recomeçar, e as limitações;
  3. a seção da Silver no `ARQUITETURA.md`, que hoje diz "uma linha por `(serie, data)`" e passa a dizer uma tabela por série.

  Um commit por passo.
- **Como o usuário roda:** no notebook de execução, fora do Git folder, com o `%run` sozinho na célula, depois de dar Pull no Git folder:
```text
%run ./lakehouse-juro-real/notebooks/silver_refino $serie="selic_meta"
```
```text
%run ./lakehouse-juro-real/notebooks/silver_refino $serie="ipca"
```
  Primeiro, a execução 0 (`$serie="x"`, para a validação), e depois cada série duas vezes seguidas.

## Suposições da spec

- A meta Selic e o IPCA de anos fechados não são revisados pela fonte. É uma hipótese, não medida (a API não guarda histórico). Se for falsa, a C1 da Bronze avisa, e a SV7 aplica a revisão.
- Não há outra. A chave primária, o retorno do `MERGE`, o fuso e o ANSI, antes hipóteses, foram medidos em 05/12/2026 (SV2, SV4 e SV7).

## Fica para a spec da Gold

- **A Selic por mês:** a Silver tem uma linha por dia. A Gold decide como agregar: a meta do último dia do mês, a média dos dias ou a taxa composta.
- **O IPCA acumulado em 12 meses:** composto (produto de `1 + variacao_mensal/100` nos 12 meses, menos 1). Precisa de 12 meses anteriores, e por isso a Silver começa em jan/2014.
- **O juro real:** a fórmula, `(1 + selic) / (1 + ipca_12m) − 1` ou a diferença simples, é uma decisão da Gold.
- **O join pelo mês:** a R3 garante que o `mes` do IPCA é o dia 01.
- **`fora_da_faixa_medida`:** a Gold não filtra; ela pode mostrar a marca.

## Fica para a spec do Job (bundle)

- Cada Silver depende da Bronze da mesma série (`depends_on`).
- As duas Silvers podem rodar em paralelo, porque são tabelas diferentes; o comentário do Job diz por quê.
- `serie` fica em cada task (`base_parameters`). A Silver não tem parâmetro de período nem `extrair`.
- `max_concurrent_runs: 1`.

## Suposições da implementação (a revisar)

(vazia. As 3 perguntas e as 22 suposições da sessão de implementação, de 05/12/2026, viraram texto desta spec no mesmo dia, aceitas pelo usuário. A pergunta 3 foi respondida ao contrário do que a sessão assumiria (a G2 usa os nomes da Bronze). A S14 e a S18 foram corrigidas: a chave primária tem o nome `<serie>_pk`, e a V4 compara o texto dos comentários. As 8 suposições da escrita do notebook, N1 a N8, também viraram texto dos blocos "Detalhes" no mesmo dia, aceitas pelo usuário. A revisão do código achou que a aspa dobrada da S4 não escapa no Databricks; a spec foi corrigida, e o código ainda precisa trocar a função `lit()`.)
