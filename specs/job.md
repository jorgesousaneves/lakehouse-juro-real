# Spec do Job: o pipeline inteiro num bundle

**Situação em 06/12/2026: completa, pronta para a implementação.** As decisões JD1 e JD3 a JD7 foram tomadas uma por uma em 06/12/2026; a JD2 junta o que as specs das camadas já decidiram. As regras marcadas *herdado* vêm das specs das camadas (seção "Fica para a spec do Job" de `specs/bronze.md`, `specs/silver.md` e `specs/gold.md`) ou do CLAUDE.md, e valem sem rediscussão.

## Estado inicial e stack

| Item | Estado em 06/12/2026 |
|---|---|
| Camadas | as três prontas e provadas, rodadas à mão: a Bronze e a Silver por `%run`, a Gold por Run all no Git folder |
| Bronze | `juro_real.bronze.selic_meta_raw` com 4.383 linhas e `juro_real.bronze.ipca_raw` com 144, de 2014 a 2025; a landing tem os 24 arquivos |
| Silver | `juro_real.silver.selic_meta` com 4.383 linhas e `juro_real.silver.ipca` com 144 |
| Gold | `juro_real.gold.juro_real_mensal` com 132 linhas (110 com juro real positivo) e `juro_real.gold.juro_real_anual` com 11 |
| `databricks.yml` | ainda não existe |
| Jobs no workspace | só um Job antigo, "New Job Nov 19, 2025", que não é deste projeto e fica como está |
| CLI | Databricks CLI v1.27.0, com `bundle validate`, `deploy`, `run`, `summary` e `destroy` (medido com `databricks bundle --help`) |
| Perfil | um perfil só em `~/.databrickscfg`, marcado como padrão e válido (medido com `databricks auth profiles`); por isso os comandos desta spec não levam `-p` |
| `.gitignore` | já exclui `.databricks/`, o estado local do bundle |

- **Ferramentas:** um bundle (`databricks.yml` na raiz do repositório), computação serverless, deploy pelo terminal.
- **Proibido:**
  - o endereço do workspace, um e-mail, um ID de warehouse ou de cluster no `databricks.yml` (o repositório é público);
  - cluster declarado (sem cluster, a task roda em serverless);
  - `serie` como parâmetro do Job (ele venceria o da task, e as duas séries carregariam a mesma; *herdado do curso*);
  - a IA rodar qualquer comando que mude o workspace (`deploy`, `run`, `destroy`).

## Nomes

| Nome | Valor |
|---|---|
| Arquivo | `databricks.yml`, na raiz do repositório, ao lado de `notebooks/` |
| Bundle (`bundle.name`) | `lakehouse-juro-real` |
| Job (chave em `resources.jobs` e `name`) | `pipeline_juro_real` |
| Target | `dev` |
| Tasks | `bronze_selic_meta`, `bronze_ipca`, `silver_selic_meta`, `silver_ipca`, `gold` |
| Notebooks | `./notebooks/bronze_ingestao.py`, `./notebooks/silver_refino.py`, `./notebooks/gold_juro_real.sql` |
| Parâmetro da task | `serie` |
| Parâmetros do Job | `ano_inicio`, `ano_fim`, `extrair` |

**Vocabulário que se digita de memória:** `databricks bundle validate`, `databricks bundle deploy`, `databricks bundle run pipeline_juro_real`.

## Fontes

- **Os três notebooks deste repositório**, já provados. Os widgets que o Job alimenta, lidos no código em 06/12/2026:
  - `bronze_ingestao.py`: `serie` (lista: `selic_meta`, `ipca`), `ano_inicio` (texto, padrão `2014`), `ano_fim` (texto, padrão `2025`) e `extrair` (lista: `sim`, `nao`; padrão `sim`). O notebook valida os quatro e recusa `ano_fim` que não seja menor que o ano corrente;
  - `silver_refino.py`: só `serie`;
  - `gold_juro_real.sql`: nenhum.
- **O curso (aula 4 e requisito 8 do projeto final):** o Job mora num `databricks.yml`, com parâmetros do Job e da task, `depends_on` entre as camadas, um deploy e uma execução completa com sucesso. O formulário de entrega pede o print do run com todas as tasks verdes.
- **A documentação do Databricks (lida em 06/12/2026):**
  - o serverless de Jobs aceita tasks de notebook, e os notebooks no serverless só excluem Scala e R ([run-serverless-jobs](https://docs.databricks.com/aws/en/jobs/run-serverless-jobs), [limitations](https://docs.databricks.com/aws/en/compute/serverless/limitations));
  - um SQL warehouse pode ser a computação de uma task de notebook escrito todo em SQL, como opção ([notebook task](https://docs.databricks.com/aws/en/jobs/notebook));
  - os parâmetros do Job descem para todas as tasks e vencem um parâmetro da task com o mesmo nome ([job-parameters](https://docs.databricks.com/aws/en/jobs/job-parameters));
  - nenhuma página diz o que acontece com um parâmetro do Job que o notebook não lê (ver a hipótese H2 da JD5).

## Decisões

### JD1. Nomes *(decidido em 06/12/2026)*
- **Regra:** os nomes da seção "Nomes". Cada task leva a camada e o valor de `serie` que ela roda.
- **Motivo:** no grafo do run, o nome da task já diz qual série cada uma carrega. É o padrão do curso (`pipeline_<assunto>`, `<camada>_<fonte>`).
- **Critério de aceite:** no `databricks bundle summary -o json`, um Job `pipeline_juro_real` com as 5 tasks desses nomes (P2 da implementação, decidido em 06/12/2026: o resumo em texto pode mostrar só o Job e o link).
- **Descartados:** nomes curtos (`bronze_selic`), que deixam o nome da task diferente do valor de `serie`.

### JD2. Tasks, ordem e parâmetros *(herdado das specs das camadas)*

| Task | Notebook | Parâmetro da task | Depende de |
|---|---|---|---|
| `bronze_selic_meta` | `./notebooks/bronze_ingestao.py` | `serie: "selic_meta"` | — |
| `bronze_ipca` | `./notebooks/bronze_ingestao.py` | `serie: "ipca"` | — |
| `silver_selic_meta` | `./notebooks/silver_refino.py` | `serie: "selic_meta"` | `bronze_selic_meta` |
| `silver_ipca` | `./notebooks/silver_refino.py` | `serie: "ipca"` | `bronze_ipca` |
| `gold` | `./notebooks/gold_juro_real.sql` | — | `silver_selic_meta` e `silver_ipca` |

- **Parâmetros do Job:** `ano_inicio: "2014"`, `ano_fim: "2025"`, `extrair: "nao"`, entre aspas (o valor chega como texto) e com o nome idêntico ao do widget (um nome errado cai no padrão do widget sem aviso).
- **Por que `extrair = nao` no Job, se o widget tem `sim`:** a landing já tem os 24 arquivos, e o Auto Loader não relê um arquivo regravado. Com `sim`, cada run faria 24 chamadas à API para gravar 0 linhas. O `sim` do widget é para quem roda a primeira vez, à mão.
- **Paralelismo:** as duas Bronzes rodam em paralelo, porque cada uma tem tabela e checkpoint próprios. As duas Silvers também, porque são tabelas diferentes: o `MERGE` que não pode ter dois ao mesmo tempo é o da mesma tabela. Um comentário no `databricks.yml` diz isso, na task `silver_ipca`.
- **A Gold é a última task** e não precisa de uma task final de conferência: a GC1 da Gold exige pelo menos 1 linha em cada tabela, então uma Gold vazia já deixa o Job vermelho (`specs/gold.md`).
- **`max_concurrent_runs: 1`:** um run novo não começa por cima de um que ainda está rodando.
- **Target:** `targets.dev` com `mode: development` e `default: true`. No `dev`, o Job aparece como `[dev <seu usuário>] pipeline_juro_real`, e os arquivos vão para a sua pasta do workspace (`.bundle/lakehouse-juro-real/dev`). O endereço do workspace vem do perfil da CLI, nunca do arquivo.
- **Critério de aceite:** o `bundle validate` termina com `Validation OK!`; no grafo do run, as duas Bronzes lado a lado, cada Silver com uma seta da sua Bronze, e a Gold com duas setas chegando.

### JD3. Sem agendamento *(decidido em 06/12/2026)*
- **Regra:** o Job não tem `schedule` nem `trigger`. Roda quando o usuário manda, pelo `bundle run`.
- **Motivo:** a Bronze só aceita anos fechados (`ano_fim` menor que o ano corrente), e o Job passa `ano_fim = 2025` e `extrair = nao`. Rodando sozinho, ele recalcularia o mesmo resultado.
- **Limite:** quando 2026 fechar, o ano novo entra com um run de parâmetros trocados, sem editar o YAML: `databricks bundle run pipeline_juro_real --params ano_fim=2026,extrair=sim`. Se o projeto passar a buscar o ano corrente (carga incremental), esta decisão é revista.
- **Descartado:** um agendamento anual, que, com `ano_fim` fixo no Job, só recalcularia o mesmo resultado.

### JD4. Sem e-mail de falha *(decidido em 06/12/2026)*
- **Regra:** o Job não tem `email_notifications`.
- **Motivo:** os runs são manuais: o `bundle run` mostra o resultado no terminal, e a tela de runs mostra cada task.
- **Limite:** se o Job ganhar agendamento, ganha também um `on_failure` com `${workspace.current_user.userName}`, que o bundle troca pelo usuário no deploy, sem pôr o e-mail no repositório.

### JD5. Deploy pelo terminal *(decidido em 06/12/2026)*
- **Regra:** o `databricks.yml` é escrito neste clone, e o ciclo é `databricks bundle validate` → `databricks bundle deploy` → `databricks bundle run pipeline_juro_real`, pelo perfil padrão da CLI. Depois de mudar no terminal: commit, push e Pull no Git folder.
- **Motivo:** o erro aparece legível no terminal, os mesmos comandos dão o mesmo resultado, e a mudança é revisada no diff do git (CLAUDE.md).
- **Critério de aceite:** o `deploy` termina sem erro, e `databricks jobs list` mostra um Job `[dev ...] pipeline_juro_real`. Um 2º `deploy` sem mudança não cria outro Job.

### JD6. A Gold roda em serverless, como as outras *(decidido em 06/12/2026)*
- **Regra:** a task `gold` é uma task de notebook sem computação declarada, como as outras quatro.
- **Hipóteses, provadas pelo 1º run:**
  - **H1:** um notebook só de SQL (`.sql`, formato source) roda no serverless de Jobs. A documentação não proíbe nem confirma com essas palavras;
  - **H2:** um notebook aceita os parâmetros do Job que não lê, sem erro: a Gold, que não tem widget, e as duas Silvers, que só leem `serie`, recebem `ano_inicio`, `ano_fim` e `extrair`. O curso afirma isso para notebooks Python; para SQL, não está medido;
  - **H3:** no modo `development`, o `max_concurrent_runs: 1` declarado continua 1. A IA que implementa lê o valor resolvido no `databricks bundle validate -o json`; se vier diferente de 1, ela para e avisa.
- **Se H1 ou H2 falhar:** a IA ou o usuário param, e a decisão volta para esta spec. O plano B já medido: um SQL warehouse achado **pelo nome**, numa variável do bundle com `lookup`, para não pôr o ID no repositório. Medido em 06/12/2026: o workspace tem um warehouse, `Serverless Starter Warehouse`.
- **Descartado:** o warehouse desde já, que dá à Gold um caminho diferente das outras tasks sem saber se é preciso.

### JD7. A prova são dois runs seguidos *(decidido em 06/12/2026)*
- **Regra:** depois do deploy, dois runs seguidos com os padrões do Job. Como as tabelas já estão carregadas, os dois são o caso "nada mudou".
- **Critério de aceite (06/12/2026), nos dois runs:**
  - as 5 tasks terminam em `SUCCESS`;
  - na saída das duas Bronzes, `extrair=nao: usando o que já está na landing`, `nesta execução 0 linhas` e a linha `OK:` com C1 a C6 conferidas;
  - na saída das duas Silvers, a linha `OK:` com `0 inseridas e 0 atualizadas` e V1 a V5 conferidas;
  - na saída da Gold, a linha `OK: juro_real.gold.juro_real_mensal com 132 meses (01/2015 a 12/2025), 110 com juro real positivo; juro_real.gold.juro_real_anual com 11 anos (2015 a 2025); GC1 a GC6 conferidas`;
  - lido no banco depois do 2º run, só leitura: Bronze 4.383 e 144, Silver 4.383 e 144, Gold 132 (110 positivos) e 11. Os números saem de `count(*)`, nunca da tela;
  - no histórico (`DESCRIBE HISTORY`): a Bronze não ganha versão; cada Silver ganha uma versão `MERGE` por run, com 0 e 0; cada tabela da Gold ganha 2 versões por run (`CREATE OR REPLACE TABLE AS SELECT` e `CHANGE COLUMNS`).
- **Run de prova dos parâmetros (P1 da implementação, decidido em 06/12/2026):** depois dos dois runs verdes, um 3º run com `--params ano_fim=2024`. **Motivo:** se o nome `ano_inicio` ou `ano_fim` estiver errado no YAML, o notebook cai no padrão do widget (2014 e 2025, iguais aos valores do Job), e os dois runs verdes passam sem aviso. **Critério de aceite:**
  - as duas tasks de Bronze terminam vermelhas na pré-condição, com `ano fora do período 2014–2024: ano=2025/dados.json` (a mensagem da B5, lida no código em 06/12/2026), e as Silvers e a Gold não rodam;
  - nada é gravado: as contagens da JD7 não mudam, e a Bronze não ganha versão;
  - o print para o formulário é o de um run verde, e não deste.
- **Motivo:** atende o requisito 8 (uma execução completa com sucesso) e mostra que o pipeline inteiro é idempotente pelo Job. O print do grafo do run com as 5 tasks verdes vai para o formulário.
- **Limite:** não prova o Job construindo tudo do zero, a partir da landing. Isso já foi provado camada a camada, por `%run`; um run do zero seria destrutivo (apaga as tabelas, os checkpoints e o histórico do Change Data Feed da Silver).
- **Descartado:** um 3º run do zero, pelo custo acima.

## Rodar de novo

| Situação | O que acontece | Critério de aceite |
|---|---|---|
| Nada mudou (2º run seguido) | a Bronze grava 0 linhas, a Silver mexe em 0, a Gold é recriada igual | as 5 tasks `SUCCESS`; as contagens da JD7 |
| `deploy` de novo, sem mudar o YAML | o Job é comparado e ajustado, não duplicado | `databricks jobs list` com um só `[dev ...] pipeline_juro_real` |
| A fonte fechou um ano novo | run com `--params ano_fim=2026,extrair=sim` (JD3) | não executado nesta spec; esperado: Bronze + 365 dias e + 12 meses, Gold 144 meses e 12 anos |
| Um arquivo da landing foi regravado com o mesmo nome | o Auto Loader não relê; a C1 da Bronze fica vermelha (`specs/bronze.md`) | o run termina vermelho na task da Bronze, e as que dependem dela não rodam |
| O run anterior falhou no meio | rodar o Job inteiro de novo: cada camada é idempotente | as 5 tasks `SUCCESS`, com as contagens da JD7 |
| A memória do processo (checkpoint) foi apagada | é o caso de recomeçar a Bronze, descrito em `specs/bronze.md`; o Job não faz isso sozinho | — |
| Dois runs ao mesmo tempo | o `max_concurrent_runs: 1` não deixa o 2º começar por cima do 1º: com a fila ligada pelo modo `development` (I8), o 2º espera o 1º terminar | nunca dois runs ao mesmo tempo |
| `databricks bundle destroy` | apaga o Job e os arquivos que o bundle enviou; as tabelas, os volumes e a landing ficam | o Job some de `databricks jobs list`; as contagens da JD7 não mudam |

## Como a execução termina

- **Sucesso:** o `bundle run` acompanha o run no terminal até o fim e termina sem erro, com as 5 tasks em `SUCCESS` e o link do run. Cada task mostra a saída do seu notebook (as linhas `OK:` da JD7), que se abre pelo link. *O formato exato da saída do `bundle run` no terminal não foi medido; o do 1º run fica declarado aqui depois.*
- **Falha:** a task que falhou termina vermelha, com a mensagem do próprio notebook (o esperado e o achado, como cada spec de camada define), e as tasks que dependem dela não rodam. O `bundle run` termina com erro.
- **Critério de aceite:** o sucesso só vale com as contagens da JD7 lidas no banco depois do run.

## Entrega

- A IA que implementa:
  - não acrescenta requisito e pergunta se algo estiver ambíguo;
  - escreve as suposições no fim desta spec;
  - não roda `deploy`, `run` nem `destroy` (pode rodar `databricks bundle validate`, que não muda nada no workspace, e mostrar a saída com o endereço do workspace e o usuário trocados por `<workspace>` e `<usuário>`: P3 da implementação, decidido em 06/12/2026);
  - entrega os comandos que o usuário roda: `validate`, `deploy`, um run e um 2º run seguido.
- Quando um critério de aceite não pega o erro que deveria pegar, ela para e avisa. O mesmo vale para as hipóteses H1, H2 e H3 da JD6.
- **Artefatos, na ordem:**
  1. `databricks.yml`, na raiz. É o único artefato da sessão de implementação, sem commit: o usuário lê o diff e faz o commit;
  2. depois dos dois runs, a seção do Job no `README.md` (como rodar pelo Job, o grafo, os parâmetros e onde mora cada um) e no `ARQUITETURA.md` (a seção "Execução").

  Um commit por passo.
- **Como o usuário roda (no terminal, na raiz do clone):**

```bash
databricks bundle validate
```

```bash
databricks bundle deploy
```

```bash
databricks bundle run pipeline_juro_real
```

  Depois do 1º run, o mesmo `bundle run` de novo. Depois dos dois runs verdes, o run de prova da JD7, que deve terminar vermelho:

```bash
databricks bundle run pipeline_juro_real --params ano_fim=2024
```

  Depois do deploy: commit, push e Pull no Git folder.

## Suposições da spec

- H1 e H2 da JD6, provadas pelo 1º run; H3, pelo `validate -o json`.
- As duas Bronzes e as duas Silvers rodando em paralelo, pelo Job, ainda não foram executadas; o 1º run prova.
- O formato da saída do `bundle run` no terminal não foi medido.

## Fica para a spec do consumo (dashboard)

- A tela lê só a Gold, e não roda o Job.

## Detalhes da implementação *(06/12/2026)*

Vieram das suposições S1 a S7 da IA que implementou o `databricks.yml`; foram lidas contra o arquivo e a configuração resolvida na revisão e viraram texto da spec, como nas outras camadas. I8 foi medida na revisão.

- I1. Os parâmetros do Job ficam em `parameters` (nome e `default`, entre aspas). O `serie` fica em `base_parameters` de cada task de Bronze e de Silver; a Gold não tem `base_parameters`.
- I2. Cada task usa `notebook_path` relativo ao arquivo (`./notebooks/...`), com a extensão (`.py` e `.sql`), e nenhuma declara computação (serverless).
- I3. O Job leva `name: pipeline_juro_real` e `max_concurrent_runs: 1`, e **não** leva `schedule`, `trigger`, `email_notifications`, `timeout_seconds`, `max_retries`, `queue`, `tags`, `permissions` nem `run_as`. A spec não cita nenhum.
- I4. Há dois comentários no YAML: o dos parâmetros do Job (valem para todas as tasks e vencem o da task, ficam entre aspas, `extrair` com `nao`) e o do paralelismo das Silvers (na task `silver_ipca`, como a JD2 pede).
- I5. O arquivo não tem `workspace.host`, `root_path`, `include`, nem `artifacts`. O `targets.dev` tem só `mode: development` e `default: true`.
- I6. A ordem das tasks no arquivo é a da tabela da JD2 (a ordem não muda o grafo, que sai dos `depends_on`).
- I7. **H3 conferida em 06/12/2026** com `databricks bundle validate -o json`: o `max_concurrent_runs` resolvido é **1**, embora o modo `development` traga o preset `jobs_max_concurrent_runs: 4`. O valor declarado vence. Nenhum `schedule`, `trigger`, `email_notifications`, cluster ou `environments` aparece no Job resolvido. O `notebook_path` resolvido não leva a extensão (é o caminho do notebook no workspace).
- I8. **Medido na revisão, em 06/12/2026** (`databricks bundle validate -o json`, que não muda nada no workspace): o Job resolvido ganha do modo `development` o prefixo `[dev <usuário>]`, uma tag `dev`, `queue: enabled: true` e `edit_mode: UI_LOCKED`. Com a fila ligada, um 2º run pedido enquanto o 1º roda **espera na fila**, em vez de ser descartado; com `UI_LOCKED`, o Job não se edita pela interface, só pelo `databricks.yml`. Nenhuma task tem computação declarada, e as dependências e os parâmetros resolvidos são os da JD2.

## Suposições da implementação (a revisar)

(vazia: S1 a S7 viraram os Detalhes da implementação I1 a I7 em 06/12/2026)
