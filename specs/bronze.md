# Spec da extração e da Bronze: juro real (SGS do Banco Central)

**Revisão de 05/12/2026 (vinda da spec da Silver):** o período passa de 2015–2025 para **2014–2025**. A Gold calcula o IPCA acumulado em 12 meses, e o de jan/2015 precisa do IPCA desde fev/2014. Pela regra, a mudança começa por esta camada. Decisões revisadas: B2 (padrão do widget `ano_inicio = 2014`), os critérios de aceite do B4, do B5 e do B6, Rodar de novo e o exemplo de Como a execução termina. As medições e as execuções de 2015–2025 continuam abaixo como fatos datados.

**Situação em 05/12/2026: completa, pronta para a implementação.** As decisões D1 a D7 foram tomadas e medidas; a licença foi medida; Rodar de novo, Como a execução termina e as mensagens de falha foram decididos. As regras marcadas como *herdado do modelo* vêm do projeto sísmico do curso (B1 a B8), pela regra de prioridade. Aquele projeto foi apagado em 05/12/2026, então as regras estão escritas por extenso aqui.

## Estado inicial e stack

| Item | Estado em 05/12/2026 |
|---|---|
| Repositório | `lakehouse-juro-real`, público no GitHub, com um commit ("Initial commit", só o README) |
| Workspace | Databricks Free Edition, computação serverless. A API do SGS responde de dentro do workspace (medido: 2015 = 365 registros da Selic) |
| Catálogo | `juro_real` ainda não existe; o notebook cria |
| Git folder e token do GitHub | ainda não existem; entram com o primeiro notebook |

- **Ferramentas:** notebook Python em formato source, Auto Loader, Delta e Unity Catalog.
- **Proibido:**
  - a IA rodar qualquer coisa no workspace real;
  - arquivo de teste dentro do projeto (testes só com uma spec de testes, em `~/projetos/testes/lakehouse-juro-real/`);
  - um número fixo nas conferências (os números ficam nesta spec, com a data).
- **Sem segredo:** o SGS não tem chave de API, então não há secret scope. O requisito 10 do projeto ("chave nunca no repositório") fica atendido por não existir chave.

## Nomes

| Nome | Valor |
|---|---|
| Catálogo (declarado uma vez: `CATALOGO`) | `juro_real` |
| Schema desta camada | `juro_real.bronze` |
| Volumes | `juro_real.bronze.landing` e `juro_real.bronze.checkpoints` |
| Tópico (`TOPICO`) | `sgs` |
| Landing | `/Volumes/juro_real/bronze/landing/sgs/<serie>/ano=AAAA/dados.json` |
| Checkpoint (um por série) | `/Volumes/juro_real/bronze/checkpoints/sgs/<serie>` |
| Tabela | `juro_real.bronze.<serie>_raw` (`selic_meta_raw`, `ipca_raw`) |
| Notebook | `notebooks/bronze_ingestao.py` |
| Widgets | `serie`, `ano_inicio`, `ano_fim`, `extrair` |

Dicionário `SERIES`, no topo do notebook:

| `serie` | `codigo` | `periodicidade` | `ano_minimo` |
|---|---|---|---|
| `selic_meta` | 432 | `diaria` | 2000 |
| `ipca` | 433 | `mensal` | 1980 |

Tudo o que é caminho ou nome de tabela é montado a partir de `CATALOGO`, `TOPICO` e da série.

## Fontes

- **API:** Sistema Gerenciador de Séries Temporais (SGS) do Banco Central.
  `https://api.bcb.gov.br/dados/serie/bcdata.sgs.<codigo>/dados?formato=json&dataInicial=dd/MM/aaaa&dataFinal=dd/MM/aaaa`
- **Séries:**
  - 432: meta Selic definida pelo Copom, % ao ano, diária;
  - 433: IPCA, variação % mensal.
- **Licença (medida em 05/12/2026 no portal de dados abertos do Banco Central, `dadosabertos.bcb.gov.br`):**
  - **432:** Open Data Commons Open Database License (**ODbL**), no conjunto `432-taxa-de-juros---meta-selic-definida-pelo-copom` (https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom).
  - **433:** **não declarada no portal do BC**. A busca por `433` não acha o IPCA, e nenhum dos 19 conjuntos com "IPCA" no título é a 433. O dado original é do IBGE; o SGS só republica.
  - A ODbL pede que a fonte seja citada e que uma base derivada publicada use a mesma licença. O repositório não publica dado (o `.gitignore` exclui o que é baixado), e o README cita as duas fontes.
- **O que a API não tem:** chave, endpoint de contagem, id do registro e campo de atualização.
- **Registro:** `{"data":"dd/MM/aaaa","valor":"<texto>"}`. Medido em 05/12/2026 nos 4.150 registros de 2015–2025:
  - as chaves são sempre e só `data` e `valor`;
  - há 0 bytes fora do ASCII;
  - nenhuma `data` foge do formato `dd/MM/aaaa`, e nenhum `valor` deixa de ser texto numérico.
- **Respostas medidas (05/12/2026):**

| Pedido | Resposta |
|---|---|
| Série diária sem datas, ou janela de mais de 10 anos | HTTP 406 |
| Janela vazia, inclusive um ano futuro | HTTP 404 `Value(s) not found` (não 204) |
| Série inexistente | HTTP 404 `A serie nao existe!` |
| Data invertida ou mal formada | HTTP 400 |

- **Janela:** as datas não têm hora, e as **duas pontas são inclusivas**. O IPCA de 01/01/2025 a 01/01/2026 deu 13 registros, porque a série mensal devolve todo mês que toca a janela. Por isso a janela de um ano é `01/01/AAAA` a `31/12/AAAA`. É uma **exceção declarada** à regra do fim exclusivo, vigiada pela C4.
- **Início das séries (medido em 05/12/2026):**
  - a 432 começa em 05/03/1999: 1999 tem 302 registros, e o primeiro ano completo é 2000, com 366;
  - a 433 começa em 01/01/1980.
- **Contagens de referência (medidas em 05/12/2026, um pedido por série e ano, todos HTTP 200):**

| Série | Por ano | 2015–2025 | 2014 (medido depois, no mesmo dia) | **2014–2025 (o período)** |
|---|---|---|---|---|
| `selic_meta` | 365; 366 em 2016, 2020 e 2024; de 01/01 a 31/12; datas distintas = contagem | 8 × 365 + 3 × 366 = 4.018 | 365, de 01/01 a 31/12, 365 datas distintas | 9 × 365 + 3 × 366 = **4.383** |
| `ipca` | 12; de 01/01 a 01/12 | 11 × 12 = 132 | 12, de 01/01 a 01/12 | 12 × 12 = **144** |
| Total | | 4.150 | 377 | **4.527** |

- **Faixa dos valores, 2015–2025:** Selic de 2,0 a 15,0; IPCA de **−0,68** a 1,62.

## Decisões

### B1. Um notebook, com a série como parâmetro *(herdado do modelo)*
- **Regra:** `bronze_ingestao` faz a extração e a carga de **uma série por execução**. O que muda entre as séries mora em `SERIES`; as funções de extração e de carga são genéricas e recebem a configuração.
- **Motivo:** o curso. Uma cópia do notebook por série diverge com o tempo.
- **Critério de aceite:** o notebook não tem nenhum `if serie == ...`. Landing, checkpoint e tabela saem só de `CATALOGO`, `TOPICO` e da série.
- **Limite:** uma série nova é uma entrada nova em `SERIES`. Um passo que só uma série precisa vira uma chave nova em `SERIES`, nunca um desvio no código.

### B2. Parâmetros validados antes de qualquer coisa (D7)
- **Regra:** a primeira célula de código lê os widgets e valida, antes de criar qualquer coisa e de chamar a API:
  - `serie` está em `SERIES`;
  - `ano_inicio` e `ano_fim` têm 4 dígitos;
  - `extrair` é `sim` ou `nao`.

  Só quando os dois anos são válidos, ela confere as relações:
  - `ano_inicio ≤ ano_fim`;
  - `ano_fim` é menor que o ano corrente em UTC;
  - `ano_inicio` é maior ou igual ao `ano_minimo` da série.

  A validação **lista todos os problemas de uma vez**, uma linha por problema, e para.
- **Widgets:** `serie` e `extrair` em lista; os anos em texto, porque a lista de valores cresceria a cada ano. Os padrões do widget são `ano_inicio = 2014` (revisado em 05/12/2026; antes era 2015), `ano_fim = 2025` e `extrair = sim`. O Job passa `extrair = nao`.
- **Motivo:**
  - um ano em andamento muda todo dia;
  - um parâmetro errado não pode criar estrutura;
  - sem o ano mínimo, `ano_inicio = 1999` só falharia na D1, com o catálogo já criado.
- **Divergência declarada:** o modelo parava no primeiro parâmetro inválido. Aqui são todos de uma vez, como manda o CLAUDE.md. Decidido em 05/12/2026.
- **Critério de aceite:** com `serie = x`, `ano_inicio = 1999`, `ano_fim = 2030` e `extrair = talvez`, a execução para com **3 linhas**, sem criar nenhum catálogo:
  - `serie` inválida;
  - `ano_fim` não é menor que o ano corrente;
  - `extrair` inválido.

  O mínimo da série não é conferido, porque a série é inválida.

  **Provado em 05/12/2026 (execução 0, por `%run` de um notebook fora do Git folder):** a execução terminou vermelha com `parâmetros inválidos (3):` e as linhas de `serie`, `extrair` e `ano_fim`, nessa ordem, e as células seguintes não rodaram. Pelo `%run`, um widget de lista aceita um valor que não está na lista; quem recusa é a validação. Logo depois, `SHOW CATALOGS LIKE 'juro_real'` voltou **0 linhas**: nada foi criado.
- **Limite:** se o Banco Central publicar dados anteriores ao mínimo de uma série, o `ano_minimo` muda nesta spec.
- **Detalhes (S2 e S3, aceitos em 05/12/2026):**
  - o padrão do widget `serie` é a 1ª entrada de `SERIES` (`selic_meta`);
  - "4 dígitos" é `[0-9]{4}`, só ASCII;
  - o ano corrente vem de `datetime.now(timezone.utc)`;
  - as linhas saem na ordem das Mensagens de falha: o formato primeiro, as relações depois.

### B3. A estrutura que a camada usa *(herdado do modelo)*
- **Regra:** depois da validação, nesta ordem:
  1. `CREATE CATALOG IF NOT EXISTS juro_real`;
  2. `CREATE SCHEMA IF NOT EXISTS juro_real.bronze`;
  3. `CREATE VOLUME IF NOT EXISTS` para `landing` e para `checkpoints`.

  Criar um schema num catálogo que não existe dá `NO_SUCH_CATALOG_EXCEPTION`, por isso a ordem importa.
- **Critério de aceite:** depois da 1ª execução, `SHOW VOLUMES IN juro_real.bronze` lista `checkpoints` e `landing`.
- **Ordem do notebook (S1, aceito em 05/12/2026):** validação (B2), estrutura (B3), extração (B4), pré-condição (B5), carga (B6 e B7), conferências (B8). O "antes de criar qualquer coisa" do B5 vale para a tabela e o checkpoint, porque o catálogo e os volumes já existem pelo B3. Com `extrair = nao` numa landing nova, a execução para em `landing vazia`.

### B4. Extração: API → landing, quando `extrair = sim` (D1 e regras herdadas)
- **Regra:** uma fatia por ano, de `ano_inicio` a `ano_fim`, com a janela `01/01/AAAA` a `31/12/AAAA`. O pedido usa `formato=json`.
- **Retry *(herdado do modelo)*:**
  - tenta de novo em 429, 5xx, timeout e erro de conexão, inclusive na queda no meio do download, até 5 vezes, com esperas de 1, 2, 4 e 8 s;
  - um 4xx (400, 404, 406) falha na hora, mostrando até 300 caracteres do corpo;
  - o timeout é de 60 s por pedido, e há uma pausa de 1 s entre um ano e o próximo.
- **Conferência antes de gravar (D1):** o SGS não tem contagem, então o esperado sai do calendário: os dias do ano (365 ou 366) para a série diária, e 12 para a mensal. Um ano **falha sem gravar** se:
  - responder 404;
  - a contagem for diferente do esperado;
  - houver data repetida;
  - alguma data cair fora do ano pedido.
- **Gravação:** grava os bytes da resposta, sem reprocessar, em `sgs/<serie>/ano=AAAA/dados.json`. Rodar de novo sobrescreve.
- **Falha por fatia:** qualquer erro dentro de um ano falha só aquele ano, e os outros seguem. No fim, a execução termina vermelha listando os anos que faltaram, antes da carga.
- **Com `extrair = nao`:** não chama a API e usa o que já está na landing.
- **Motivo (D1, medido em 05/12/2026):** os 22 pedidos de 2015–2025 deram 200, com a contagem exata do calendário. Nenhum ano deu 404, então um 404 num ano fechado quer dizer que a fonte quebrou, e não que o ano está vazio. Isso substitui o `/count ≠ recebidos` do modelo.
- **Critério de aceite:** com 2014–2025, cada série termina com 12 anos conferidos e 12 arquivos. A 2ª extração seguida continua com 12 arquivos.
- **Limite:** a regra vale só para ano fechado, garantido pelo B2. Se o Banco Central passar a 432 para só dias úteis, todo ano falha. É o alarme certo, e a mudança começa por esta spec.
- **Detalhes (S4 a S10, aceitos em 05/12/2026):**
  - **S4:** "até 5 vezes" quer dizer 5 tentativas no total, com 4 esperas (1, 2, 4 e 8 s). A queda no meio do download é `requests.ConnectionError` ou `ChunkedEncodingError`. A pausa de 1 s fica só entre um ano e o próximo.
  - **S5:** um 200 que não é uma lista JSON falha o ano, sem retry.
  - **S6:** um status 2xx ou 3xx diferente de 200 (ex.: 204) é tratado como 4xx: falha na hora, com `HTTP <código>: <corpo>`.
  - **S7:** uma data fora de `dd/MM/aaaa`, ou um registro sem `data`, falha o ano pela mensagem de erro imprevisto (`<Tipo>: <mensagem>`). Medido: 0 casos em 4.150 registros.
  - **S8:** "N datas repetidas" conta os registros além da 1ª ocorrência (`len − distintas`), e o exemplo é a 1ª data que se repete.
  - **S10:** o resumo `N de M anos falharam: ...` é levantado depois de a tabela de anos ser impressa, antes da pré-condição e da carga.
- **Limite da gravação (S9, aceito em 05/12/2026):** a gravação usa `open(..., "wb")` no caminho do volume, sobrescrevendo, **sem escrita atômica**. Se ela cair no meio, sobra um `dados.json` truncado: a pré-condição deixa passar (o nome está certo), mas a carga ou a C1 e a C3 ficam vermelhas. A correção é rodar de novo com `extrair = sim` e, se a carga já leu o arquivo truncado, recomeçar a camada (B8).

### B5. Pré-condição da carga (D2)
- **Regra:** antes de ler `sgs/<serie>/`, têm que existir todas as pastas `ano=AAAA/` de `ano_inicio` a `ano_fim`, cada uma com exatamente um arquivo `dados.json`, e nada mais. A execução para antes de criar ou gravar qualquer coisa, com uma linha por problema, se encontrar:
  - um ano faltando;
  - uma pasta vazia;
  - um nome fora do padrão;
  - um ano fora do período (ex.: `ano=2013/`).

  A pré-condição roda com os dois valores de `extrair`, depois da extração e antes da carga.
- **Motivo:** pela D1, um ano que falha não é gravado. Sem a pré-condição, uma carga com `extrair = nao` leria um buraco.
- **Critério de aceite:** com 2014–2025, a landing de cada série tem 12 pastas e 12 arquivos.
- **Limite:** a Bronze fica sempre igual ao período do Job. Para **encolher** o período, é preciso recomeçar a camada, apagando os arquivos de fora, a tabela e o checkpoint. Para **alargar**, basta extrair os anos novos.
- **Detalhes (S11 e S12, aceitos em 05/12/2026):**
  - uma landing sem nenhuma entrada, ou uma pasta que não existe, dá só `landing vazia`, sem os outros problemas;
  - uma entrada que não é uma pasta `ano=AAAA` dá `nome inesperado: <nome>`;
  - um arquivo diferente de `dados.json` dentro de um ano dá `nome inesperado: ano=AAAA/<nome>`. Se o `dados.json` também não existir, aparece ainda `ano=AAAA/ sem dados.json`;
  - um ano fora do período dá uma linha por arquivo (`ano=2013/dados.json`), ou `ano=2013/` se a pasta estiver vazia.

### B6. Carga: landing → Bronze com o Auto Loader (D3, D4 e D5)
- **Regra:** `format("cloudFiles")` com estas opções:
  - `cloudFiles.format = json` e `multiLine = true`;
  - `encoding = UTF-8` e `cloudFiles.inferColumnTypes = true`;
  - `cloudFiles.schemaLocation = <checkpoint>/_schema`;
  - `cloudFiles.partitionColumns = ano` e `pathGlobFilter = dados.json`;
  - `trigger(availableNow=True)`, com `awaitTermination()` antes de contar.
- **Grão (D3):** 1 linha = 1 registro. O leitor JSON abre a lista do arquivo em uma linha por item, sem alterar nada. É uma **exceção declarada** à regra "o grão é o da entrega", vigiada pela C1 e pela C3.
- **Colunas:**
  - da fonte: `data` e `valor`;
  - de auditoria: `_ingested_at` (`current_timestamp()`) e `_source_file` (`_metadata.file_path`);
  - `ano`, da pasta (D4);
  - `_rescued_data`, do Auto Loader.

  Não há coluna `serie` (D5): a série fica no nome da tabela, e a Silver acrescenta a coluna.
- **Motivo (medido no workspace em 05/12/2026, num catálogo descartável apagado depois):**
  - **D3:** dois arquivos inventados, com 3 e 2 itens, mais a Selic 2016 real, deram 3 + 2 + 366 = 371 linhas. `data` e `valor` saíram como `string`, e o `"0012"` foi preservado. A alternativa, ler como texto inteiro, deu 3 linhas (114, 77 e 13.909 caracteres, igual aos bytes); foi descartada porque deixaria para a Silver abrir a lista com `from_json`, que devolve nulo em vez de erro.
  - **D4:** com o ano no nome do arquivo, o `partitionColumns` deu `ano` **nulo nas 5 linhas, sem erro nem aviso**. Com o ano na pasta, deu 2001 e 2002 como `int`.
- **Critério de aceite:**
  - `typeof(data)` = `string`, `typeof(valor)` = `string` e `typeof(ano)` = `int`;
  - com 2014–2025, `selic_meta_raw` tem **4.383** linhas e `ipca_raw` tem **144** (com 2015–2025 eram 4.018 e 132).
  - **Alargar o período para 2014** (rodar com `ano_inicio = 2014` e `extrair = sim` sobre a Bronze de 2015–2025): a extração grava 12 arquivos, e a carga lê só o novo `ano=2014/dados.json`. O resultado é `nesta execução 365 linhas; total 4.383` na Selic, e `nesta execução 12 linhas; total 144` no IPCA, com C1 a C6 conferidas em 12 arquivos.

  **Provado em 05/12/2026 (alargamento para 2014):** Selic com 12 de 12 anos, 4.383 registros, `nesta execução 365 linhas; total 4.383 linhas`, `bate = sim` nos 12 anos e histórico v0–v3 (3.653 + 365 + 365 = 4.383). IPCA com 12 de 12 anos, 144 registros, `nesta execução 12 linhas; total 144 linhas` e histórico v0–v3 (120 + 12 + 12 = 144). Nas duas, a linha `OK:` com C1 a C6 conferidas. Total: **4.527**.

  **Execução 1 da Selic (05/12/2026, `extrair = sim`):** 11 de 11 anos, 4.018 registros na extração, `nesta execução 4.018 linhas`, `bate = sim` nos 11 anos, e a linha `OK:` final com C1 a C6 conferidas. Tipos conferidos no mesmo dia: `typeof(data)` = `string`, `typeof(valor)` = `string` e `typeof(ano)` = `int`, numa linha só, com 4.018 linhas. `SHOW VOLUMES IN juro_real.bronze` lista `checkpoints` e `landing`, o que cumpre o critério do B3.

  **Execução 4, IPCA (05/12/2026, `extrair = sim`):** 11 de 11 anos com 12 registros cada, 132 na extração, `nesta execução 132 linhas`, `bate = sim` nos 11 anos, `DESCRIBE HISTORY` com v0 `CREATE TABLE`, v1 com 120 e v2 com 12 (120 + 12 = 132), e a linha `OK:` final com C1 a C6 conferidas. Total das duas séries: 4.018 + 132 = **4.150**, igual à medição da fonte.
- **Limite:** um campo novo na fonte vai para o `_rescued_data` (C5). Se o arquivo deixar de ser uma lista, a C1 falha e esta decisão é revista.
- **Detalhes (S13 e S14, aceitos em 05/12/2026):**
  - `toTable` grava com `checkpointLocation` = o checkpoint da série, sem `mergeSchema`;
  - a ordem das colunas é a que o Auto Loader der;
  - "nesta execução" usa `spark.catalog.tableExists` para saber o total de antes.
- **`_source_file` (S21, medido):** na medição do grão, em 05/12/2026, o `_metadata.file_path` saiu como `/Volumes/medicao_tmp/grao/arquivos/landing/ano=2001.json`, ou seja, contém o caminho da landing. O caminho relativo das mensagens é tirado cortando esse prefixo.

### B7. Idempotência e checkpoint *(herdado do modelo)*
- **Regra:** um checkpoint por série, derivado de `TOPICO` e da série. Rodar de novo lê só arquivo novo.
- **Critério de aceite:** a 2ª carga seguida grava 0 linhas, e o `DESCRIBE HISTORY` da tabela não ganha versão nova.
  **Provado em 05/12/2026 (execução 2 da Selic, `extrair = nao`, logo depois da 1):** `nesta execução 0 linhas; total 4.018 linhas`; o `DESCRIBE HISTORY` continuou com v0, v1 e v2; C1 a C6 conferidas.
  **Provado em 05/12/2026 (execução 3 da Selic, `extrair = sim`):** os 11 arquivos foram regravados (`OK: 11 de 11 anos, 4.018 registros`) e a carga gravou `0 linhas`, com o `DESCRIBE HISTORY` ainda em v0, v1 e v2. O Auto Loader não relê um arquivo regravado no mesmo caminho (`allowOverwrites = false`).
- **Limite (declarado, decidido em 05/12/2026: aceitar e vigiar):** o Auto Loader reconhece o arquivo pelo caminho (`cloudFiles.allowOverwrites` fica no padrão, `false`). Se a fonte revisar um ano e a extração regravar `dados.json` no mesmo caminho, a revisão **não entra sozinha** na Bronze. A C1 compara o conteúdo, e não só a contagem, então a execução termina vermelha. A correção é recomeçar a camada (B8). *Hipótese, não medida (a API não guarda histórico):* a meta Selic e o IPCA de anos fechados não são revisados.
- **Descartadas:** uma versão por extração (`ano=AAAA/extraido=AAAA-MM-DD.json`) reabriria a D2 e as conferências; só declarar o limite deixaria a revisão passar em silêncio.

### B8. Conferências, depois da escrita (D6)
- **Regra:** as conferências leem da tabela e comparam com a landing listada e relida de novo e com o calendário calculado, nunca com números fixos. Todas rodam, todas as falhas aparecem juntas, e uma falha deixa a execução vermelha.

| | Conferência | O que pega |
|---|---|---|
| C1 | em cada arquivo, as linhas `(data, valor)` na tabela = os registros do arquivo relido da landing, em número e em conteúdo, contando repetições: o que está na tabela e não no arquivo dá 0, e o que está no arquivo e não na tabela dá 0 | registro perdido na leitura; arquivo lido duas vezes (daria o dobro); revisão da fonte que chegou à landing mas não à Bronze (B7) |
| C2 | os arquivos distintos em `_source_file` = os arquivos esperados na landing, sem faltar nem sobrar | arquivo que não entrou |
| C3 | em cada arquivo, as linhas = os dias do calendário (365 ou 366 na diária, 12 na mensal) | arquivo trocado na landing antes de uma carga com `extrair = nao` |
| C4 | `ano` sem nulo e igual a `substring(data, 7, 4)` | o nulo silencioso do `partitionColumns`; data fora da janela |
| C5 | `_rescued_data` nulo em todas as linhas | a fonte mudar de formato |
| C6 | nenhum `�` (U+FFFD) em `data` e `valor` | o encoding quebrar |

- **Motivo:**
  - a C1 substitui a C1 do modelo (`metadata.count`, que o SGS não tem) e absorve a C3 do modelo;
  - a C3 vigia a exceção da D3;
  - a C4 vem da medição da D4;
  - a C6 segue a regra geral da Bronze, mesmo com 0 bytes fora do ASCII medidos.
- **Correção de uma falha *(herdado do modelo)*:** recomeçar do zero, apagando a tabela **e** o checkpoint da série, e rodar de novo com `extrair = nao`:
```python
spark.sql("DROP TABLE IF EXISTS juro_real.bronze.<serie>_raw")
dbutils.fs.rm("/Volumes/juro_real/bronze/checkpoints/sgs/<serie>", True)
```
  O `dbutils.fs.rm` pode deixar a pasta vazia visível ao Python. Nesse caso, apague a casca com `os.rmdir`. Esses comandos ficam nesta spec, fora do notebook.
- **Mensagens:** estão na seção "Mensagens de falha", depois de Como a execução termina.
- **Detalhes (S15 a S19, aceitos em 05/12/2026):**
  - **S15:** a C1 relê cada arquivo com `json.loads` do Python, independente do Spark, e compara multiconjuntos `(data, valor)` por arquivo. A tabela é coletada para o driver, o que serve para milhares de linhas. Limite: se uma série diária passar de algumas décadas, revisar.
  - **S16:** `_source_file` vira caminho relativo cortando o prefixo da landing da série. Se o prefixo não for achado, o caminho inteiro fica e aparece em "sobram" da C2.
  - **S17:** a C4 compara `cast(ano as string)` com `substring(data, 7, 4)` de forma null-safe: o nulo conta como violação, e nenhum `CAST` de texto para número é feito, para não depender do modo ANSI.
  - **S18:** a coluna `bate` da tabela ano a ano junta a C1 e a C3 daquele ano. A tabela é impressa sempre; as falhas são levantadas depois do `DESCRIBE HISTORY`, juntas, na ordem C1 a C6.
  - **S19:** o `DESCRIBE HISTORY` imprime todas as versões, com versão, operação e `numOutputRows`.
  - **C2 (correção de 05/12/2026):** a C2 lista a landing de novo (os `dados.json` das pastas `ano=AAAA`), e não usa a lista esperada do período. Assim ela não depende da pré-condição.

## Rodar de novo

Decidido em 05/12/2026. Os números são de **uma série** com o período 2014–2025 (revisado em 05/12/2026): Selic com 12 arquivos e 4.383 linhas; no IPCA, troque por 12 arquivos e 144 linhas.

| Situação | O que acontece | Critério de aceite |
|---|---|---|
| Nada mudou, `extrair = nao` | o Auto Loader não acha arquivo novo | 0 linhas gravadas, nenhuma versão nova no `DESCRIBE HISTORY`, C1–C6 OK |
| Nada mudou, `extrair = sim` (arquivo regravado com o mesmo nome e os mesmos bytes) | os 12 arquivos são regravados; o Auto Loader não relê um caminho que já conhece | 12 arquivos na landing, 0 linhas gravadas, total continua 4.383, C1–C6 OK |
| A fonte publicou versão nova de um ano (revisão) | a extração regrava o arquivo, e o Auto Loader não relê (limite do B7) | **a C1 fica vermelha** nesse arquivo; depois da correção do B8, C1–C6 OK com o valor novo |
| A execução anterior falhou na extração | pela D1, os anos que falharam não foram gravados; a carga não começa (a pré-condição do B5 barra) | a nova execução com `extrair = sim` termina com 12 de 12 anos, 4.383 linhas, C1–C6 OK |
| As conferências falharam depois da escrita | correção do B8: apagar a tabela **e** o checkpoint, e rodar com `extrair = nao` | 4.383 linhas, C1–C6 OK |
| Checkpoint apagado, tabela mantida (memória do processo apagada) | o Auto Loader relê tudo e duplica | **a C1 fica vermelha**: 8.766 linhas = 2 × 4.383; a correção é a do B8 |
| Tabela apagada, checkpoint mantido | o Auto Loader acha que já leu tudo, e a tabela volta vazia | **C1, C2 e C3 ficam vermelhas** (S20, corrigido em 05/12/2026): 0 arquivos na tabela e 12 na landing; em cada arquivo, 0 linhas contra os registros do arquivo e do calendário. A correção é a do B8 |
| Duas execuções ao mesmo tempo | da **mesma** série: impedido pelo `max_concurrent_runs: 1` do Job (à mão, não rode duas); de séries **diferentes**: permitido, porque cada uma tem tabela e checkpoint próprios | `max_concurrent_runs: 1` no bundle; com as duas séries em paralelo, 4.383 + 144 = 4.527 linhas, C1–C6 OK nas duas |

## Como a execução termina

Decidido em 05/12/2026: a saída segue a estrutura do modelo.

- **Regra:**
  - o sucesso só aparece depois da escrita e de todas as conferências, com números lidos do banco e milhar com ponto;
  - a falha diz o que se esperava e o que se achou, e termina vermelha.
- **Sucesso** (1ª execução, `selic_meta`, 2014–2025, `extrair = sim`, Bronze vazia):
```
serie=selic_meta ano_inicio=2014 ano_fim=2025 extrair=sim

[extração]
ano   esperado  recebidos  situação
2014       365        365  gravado
...   (uma linha por ano)
2025       365        365  gravado
OK: 12 de 12 anos, 4.383 registros, 12 arquivos em /Volumes/juro_real/bronze/landing/sgs/selic_meta/

[pré-condição]
OK: landing pronta: ano=2014 a ano=2025, 12 arquivos dados.json

[carga]
selic_meta_raw: nesta execução 4.383 linhas; total 4.383 linhas

[conferências]
ano   calendario  no_arquivo  na_bronze  bate
2014         365         365        365  sim
...   (uma linha por ano)
DESCRIBE HISTORY: versão, operação, linhas gravadas
OK: juro_real.bronze.selic_meta_raw com 4.383 linhas de 12 arquivos (2014–2025); C1 a C6 conferidas
```
- **Números:**
  - "nesta execução" é o total depois da carga menos o total antes (0 se a tabela não existia);
  - `calendario` é calculado (os dias do ano, ou 12);
  - `no_arquivo` é a contagem do arquivo relido da landing;
  - `na_bronze` é lido da tabela.
- **O que muda entre execuções, declarado:**
  - com `extrair = nao`, o bloco da extração vira uma linha só: `extrair=nao: usando o que já está na landing`;
  - na 2ª execução seguida, aparece `nesta execução 0 linhas`, e o total não muda;
  - o `DESCRIBE HISTORY` não ganha versão nova, mas o número da versão e a hora variam;
  - nenhum `_ingested_at` é impresso.
  - a saída começa com a **célula Markdown** do notebook (as decisões B1 a B8), exibida formatada pelo `%run` ou pelo Job, e só depois vem a linha `serie=...`. É documentação, igual em toda execução; fica aceita (decidido em 05/12/2026, depois da execução 4);
  - o Databricks exibe sozinho, na saída, uma linha de resumo para cada variável DataFrame criada no nível de cima de uma célula: `leitura:pyspark.sql.connect.dataframe.DataFrame = [data: string, valor: string ... 4 more fields]`, depois do bloco da pré-condição, e `tabela:...` com o mesmo resumo, depois do bloco da carga. Não vêm de nenhum `print`, são iguais em toda execução e ficam aceitas (decidido em 05/12/2026, depois da execução 1);
  - o `DESCRIBE HISTORY` pode mostrar mais de uma versão `STREAMING UPDATE` numa mesma execução, porque o Auto Loader grava em lotes. Medido na execução 1 da Selic (05/12/2026): v0 `CREATE TABLE`, v1 com 3.653 linhas e v2 com 365, somando 4.018.
- **Falha**, onde a execução para e fica vermelha:
  1. **validação (B2):** todos os problemas de uma vez; nada é criado;
  2. **extração (B4):** os anos que falharam; os anos bons ficam gravados e a carga não roda;
  3. **pré-condição (B5):** uma linha por problema; a carga não roda;
  4. **conferências (B8):** uma linha por falha, com o esperado e o achado; a tabela já foi escrita, e a correção é a do B8.

  O texto de cada mensagem está na seção "Mensagens de falha", logo abaixo.
- **Critério de aceite:** a linha `OK:` final aparece uma vez só, como a última linha, e só quando C1 a C6 passam. Numa execução vermelha, nenhuma linha começa com `OK: juro_real.bronze`.

## Mensagens de falha

Decidido em 05/12/2026.

- **Regras:**
  - cada mensagem diz o esperado e o achado;
  - nenhum valor esperado é fixo no texto: as séries saem de `SERIES`, os anos saem do período, e as contagens saem do calendário;
  - cada arquivo é identificado pelo caminho **relativo à landing da série** (`ano=2017/dados.json`), e a pasta completa da série aparece uma vez, no cabeçalho. É uma divergência declarada do modelo, que usava o caminho completo em toda linha;
  - "até 300 caracteres" é o corpo da resposta cortado.
- Os valores dos exemplos abaixo são ilustrativos.

**Validação (B2):** uma linha por problema, todos juntos.
```
parâmetros inválidos (N):
  serie inválida: 'x' (esperado: selic_meta ou ipca)
  ano_inicio inválido: '15' (esperado: 4 dígitos)
  ano_fim inválido: 'abc' (esperado: 4 dígitos)
  extrair inválido: 'talvez' (esperado: sim ou nao)
  ano_inicio 2020 maior que ano_fim 2015
  ano_fim 2026 não é menor que o ano corrente (2026, UTC)
  ano_inicio 1999 menor que o mínimo da série selic_meta (2000)
```

**Extração (B4):** o motivo de cada ano que falhou, e um resumo antes da carga.
```
HTTP 404: Value(s) not found                       (qualquer 4xx: até 300 caracteres do corpo)
falhou 5 vezes; último erro: HTTP 503              (ou <Tipo>: <texto>)
não respondeu uma lista JSON: <até 300 caracteres>
esperado 366 registros (calendário), vieram 300; nada gravado
3 datas repetidas (ex.: 05/03/2020); nada gravado
2 datas fora de 2020 (ex.: 01/01/2021); nada gravado
<TipoDoErro>: <mensagem>                           (erro imprevisto)

2 de 12 anos falharam: 2017 (HTTP 404: Value(s) not found), 2020 (esperado 366 registros (calendário), vieram 300; nada gravado)
```

**Pré-condição (B5):** nesta ordem.
```
landing não está pronta para a Bronze (pasta: /Volumes/juro_real/bronze/landing/sgs/selic_meta):
  landing vazia
  faltam anos: ano=2017, ano=2020
  ano=2018/ sem dados.json
  ano fora do período 2014–2025: ano=2013/dados.json
  nome inesperado: ano=2016/dados (1).json
```

**Conferências (B8):** todas juntas, na ordem C1 a C6.
```
N falha(s) na conferência da Bronze (pasta: /Volumes/juro_real/bronze/landing/sgs/selic_meta):
  C1 ano=2017/dados.json: tabela 730 linhas, arquivo 365 registros; 365 na tabela e não no arquivo, 0 no arquivo e não na tabela (esperado 0 e 0)
  C2 arquivos na tabela 11, na landing 12; faltam: ano=2020/dados.json; sobram: nenhum
  C3 ano=2017/dados.json: 730 linhas, calendário 365
  C4 ano=2019/dados.json: 2 linhas com ano nulo ou diferente do ano da data (esperado 0)
  C5 ano=2021/dados.json: 365 linhas com _rescued_data (esperado 0); exemplo: <até 300 caracteres>
  C6 ano=2022/dados.json: 1 linha com � em data ou valor (esperado 0)
```

## Entrega

- A IA que implementa:
  - não acrescenta requisito e pergunta se algo estiver ambíguo;
  - escreve as suposições no fim desta spec;
  - nunca roda nada no workspace real;
  - entrega os comandos que o usuário roda: uma execução e uma segunda, seguida.
- Quando uma conferência não pega o erro que deveria pegar, ela para e avisa, em vez de ajustar uma à outra.
- **Artefatos, na ordem:**
  1. `notebooks/bronze_ingestao.py`, com uma **célula Markdown** no topo citando as decisões desta spec. Não pode ser uma docstring: em notebook, um texto solto é impresso como saída cru (decidido em 05/12/2026, depois da execução 0). O `%run` e o Job exibem a célula Markdown **formatada** no topo da saída (visto na execução 4); isso fica aceito e declarado em Como a execução termina;
  2. o `.gitignore` (decidido em 05/12/2026): `.databricks/` (estado local do bundle), `__pycache__/`, `.venv/`, `.ipynb_checkpoints/` e configurações pessoais (`.vscode/`, `.idea/`, `.env`). Os dados moram nos volumes, não no disco;
  3. o `README.md` (fonte e licença, grão da tabela, como rodar do zero, limitações, e a seção "onde a IA errou e como eu descobri", começando vazia);
  4. o `ARQUITETURA.md`.

  Um commit por passo.
- **Como o usuário roda (respondido em 05/12/2026):** com `%run ./lakehouse-juro-real/notebooks/bronze_ingestao $serie="..." $ano_inicio="..." $ano_fim="..." $extrair="..."`, de um notebook `executar_bronze` na pasta de usuário, **fora do Git folder**, para não virar mudança pendente do repositório (ainda sem Job). O `%run` fica sozinho na célula.

## Suposições da spec

- As regras marcadas *herdado do modelo* (B1, B3, retry e timeouts do B4, B7 e a correção do B8) não foram rediscutidas para o SGS. Elas valem pela regra de prioridade.
- A meta Selic e o IPCA de anos fechados não são revisados pela fonte. É uma hipótese, não medida (ver o limite do B7); se for falsa, a C1 avisa.

## Fica para a spec da Silver

- A chave é `(serie, data)`, e a coluna `serie` é acrescentada pela tradução (D5).
- A versão precisa de um critério nosso: o SGS não tem campo de atualização.
- Conversões:
  - `data` de `dd/MM/aaaa` para DATE, com o formato declarado;
  - `valor` de texto para DECIMAL.
- **O IPCA tem valor negativo** (deflação; mínimo −0,68 em 2015–2025). Uma regra de qualidade "valor ≥ 0" jogaria fora dado bom.

## Fica para a spec do Job (bundle)

- Parâmetros:
  - `serie` em cada task (`base_parameters`);
  - `ano_inicio`, `ano_fim` e `extrair` (com `nao`) no Job.
- As duas bronzes rodam em paralelo.
- `max_concurrent_runs: 1`.

## Suposições da implementação (a revisar)

(vazia. As 21 anotadas em 05/12/2026, S1 a S21, viraram texto do B2 ao B8 e de Rodar de novo no mesmo dia, aceitas pelo usuário. A S20 corrigiu Rodar de novo, e a S21 virou fato medido.)
