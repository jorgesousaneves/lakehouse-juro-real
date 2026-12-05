# lakehouse-juro-real

Pipeline medalhão de juro real (Selic × IPCA, SGS do Banco Central) no Databricks.

**A pergunta:** a Selic pagou acima da inflação? Mês a mês, de 2015 a 2025, compara a meta Selic com o IPCA acumulado em 12 meses e calcula o juro real.

**Estado em 05/12/2026:** a extração, a Bronze e a Silver estão prontas e provadas no workspace. A Gold ainda não existe.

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
| gold | — | a fazer | — |

O desenho das camadas e o porquê de cada uma estão no [ARQUITETURA.md](ARQUITETURA.md). As decisões, com o número medido que motivou cada uma, estão em [specs/bronze.md](specs/bronze.md) e [specs/silver.md](specs/silver.md).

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

## Limitações

- **Revisão da fonte:** se o Banco Central revisar um valor de um ano já carregado, a revisão não entra sozinha. A C1 fica vermelha, e a correção é recomeçar a série do zero. Que a meta Selic e o IPCA de anos fechados não são revisados é uma hipótese, porque a API não guarda histórico.
- **Só anos fechados:** o ano corrente é recusado, porque viria incompleto.
- **Gravação não atômica na landing:** uma queda no meio deixa um arquivo truncado. As conferências pegam, mas o conserto é manual.
- **Licença do IPCA:** não declarada no portal do Banco Central.
- **A Silver não apaga:** uma data que some da Bronze (por exemplo, numa Bronze recomeçada com um período menor) fica na Silver. A V1 e a V2 ficam vermelhas, e a correção é recomeçar a Silver.
- **Faixa da R4 fixa:** foi medida em 2014–2025, e um extremo novo só gera um aviso (a meta Selic chegou a 26,50 em 31/05/2003). Quando um extremo real aparecer, a faixa é revista na spec, e a Silver é recomeçada.
- **Recomeçar a Silver apaga o histórico do Change Data Feed** daquela tabela. Ele se refaz a partir da Bronze, mas as revisões antigas deixam de aparecer.
- **Ainda sem Job:** por enquanto, as execuções são feitas por `%run`. O Job no bundle é um passo seguinte.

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
