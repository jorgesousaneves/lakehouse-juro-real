# Spec da Gold: juro real (SGS do Banco Central)

**Situação em 06/12/2026: completa, pronta para a implementação.** As decisões GD1 a GD11 foram tomadas uma por uma e medidas na Silver em 06/12/2026, pela CLI, com consultas só de leitura. As regras marcadas *herdado do CLAUDE.md* são as práticas da camada Gold, que valem sem rediscussão.

## Estado inicial e stack

| Item | Estado em 06/12/2026 |
|---|---|
| Silver | pronta e provada (execuções 0 a 4 em 05/12/2026): `juro_real.silver.selic_meta` com 4.383 linhas (01/01/2014 a 31/12/2025) e `juro_real.silver.ipca` com 144 linhas (01/01/2014 a 01/12/2025), V1 a V5 OK |
| Schema `juro_real.gold` | ainda não existe; o notebook cria |
| Fuso e ANSI | `Etc/UTC` e ANSI ligado, no warehouse e no serverless de notebook (medido em 05/12/2026, spec da Silver) |
| Falha num SQL | `SELECT raise_error('...')` e `SELECT assert_true(cond, '...')` param a execução com `USER_RAISED_EXCEPTION` e a mensagem (medido em 06/12/2026) |

- **Ferramentas:** um notebook só de SQL, Delta e Unity Catalog, em serverless.
- **Proibido:**
  - a IA rodar qualquer coisa no workspace real;
  - arquivo de teste dentro do projeto;
  - um número fixo nas conferências (os números ficam nesta spec, com a data);
  - ler de outra coisa que não seja a Silver;
  - Python no notebook da Gold: a regra de negócio mora só no SQL (*herdado do CLAUDE.md*).

## Nomes

| Nome | Valor |
|---|---|
| Catálogo | `juro_real` |
| Schema de leitura | `juro_real.silver` (`selic_meta`, `ipca`) |
| Schema desta camada | `juro_real.gold` |
| Tabelas | `juro_real.gold.juro_real_mensal` e `juro_real.gold.juro_real_anual` |
| Definição única do cálculo | a view temporária `calculo_mensal`, usada pelas duas tabelas |
| Notebook | `notebooks/gold_juro_real.sql` (SQL, sem widget) |

**Vocabulário que se digita no consumo:** `mes`, `ano`, `selic_12m_pct`, `ipca_12m_pct`, `juro_real_12m_pct`, `juro_real_positivo`, `tem_valor_fora_da_faixa`, `selic_ano_pct`, `ipca_ano_pct`, `juro_real_ano_pct` e `meses_juro_real_positivo`.

## Fontes

- **A única fonte é a Silver**, descrita em `specs/silver.md`. A origem dos dados (SGS 432, licença ODbL; SGS 433, licença não declarada no portal do BC, dado do IBGE) está em `specs/bronze.md`.
- **Medido na Silver em 06/12/2026, com as regras desta spec:**
  - os 132 meses de jan/2015 a dez/2025 têm a janela completa: 12 meses de IPCA e todos os dias da Selic (365 ou 366);
  - em **110** deles o juro real em 12 meses foi positivo;
  - por ano (o ano fechado é a janela de janeiro a dezembro):

| Ano | `selic_ano_pct` | `ipca_ano_pct` | `juro_real_ano_pct` | `meses_juro_real_positivo` |
|---|---|---|---|---|
| 2015 | 13.4702 | 10.6735 | 2.5270 | 12 |
| 2016 | 14.1789 | 6.2881 | 7.4240 | 12 |
| 2017 | 10.1360 | 2.9473 | 6.9828 | 12 |
| 2018 | 6.5807 | 3.7455 | 2.7329 | 12 |
| 2019 | 6.0337 | 4.3060 | 1.6563 | 12 |
| 2020 | 2.8820 | 4.5173 | −1.5646 | 9 |
| 2021 | 4.5147 | 10.0611 | −5.0393 | 0 |
| 2022 | 12.5378 | 5.7848 | 6.3837 | 5 |
| 2023 | 13.2948 | 4.6211 | 8.2906 | 12 |
| 2024 | 10.9394 | 4.8313 | 5.8266 | 12 |
| 2025 | 14.4138 | 4.2644 | 9.7343 | 12 |
| **Total** | | | | **110** |

  A soma confere: 8 × 12 + 9 + 0 + 5 = 110 (oito anos com 12 meses, mais 9 em 2020, 0 em 2021 e 5 em 2022).
- **Hipótese (não medida aqui):** o IPCA de cada ano da tabela bate com o IPCA anual que o IBGE divulga (10,67% em 2015, 4,83% em 2024). Vale como gabarito externo; quem quiser conferir olha no site do IBGE.

## Decisões

### GD1. Duas tabelas, uma por pergunta *(decidido em 06/12/2026)*
- **Regra:**
  - `juro_real_mensal` responde "mês a mês, a Selic dos últimos 12 meses pagou acima da inflação dos mesmos 12 meses?";
  - `juro_real_anual` responde "em cada ano, a Selic pagou acima da inflação, e em quantos meses do ano?".
- **Motivo:** o requisito 6 do projeto pede pelo menos 2 Gold. A anual é uma pergunta de verdade (o ano fechado), e se confere com a mensal.
- **Critério de aceite:** as duas tabelas existem, cada uma com o comentário da seção "Contrato", cuja primeira frase declara o grão.
- **Descartadas:** um resumo de 1 linha do período (quase só um `SELECT` sobre a mensal); uma tabela de períodos seguidos de juro real negativo (SQL de ilhas e lacunas, difícil de conferir).

### GD2. A Selic do mês é a acumulada nos mesmos 12 meses do IPCA *(decidido em 06/12/2026)*
- **Regra:** para o mês M, a janela vai do primeiro dia de M − 11 ao último dia de M. A Selic da janela é a meta composta dia a dia nessa janela (GD4), e o IPCA da janela é o produto de `(1 + variacao_mensal/100)` dos meses M − 11 a M, menos 1.
- **Motivo:** mede o que a Selic "pagou" de fato no mesmo período da inflação. Medido em 06/12/2026 nos 132 meses: com a meta do fim do mês no lugar, o juro real seria positivo em 112 meses, e não em 110; o sinal mudaria em 8 meses (jul–set/2020 e fev–jul/2022), com até 4,69 p.p. de diferença. Em 2022, a meta do fim do mês diria "positivo" quando quem aplicou na Selic dos 12 meses perdeu para a inflação.
- **Critério de aceite:** a GC2 confere, em cada linha, que a janela tem 12 meses de IPCA e todos os dias do calendário na Selic.
- **Limites:**
  - é uma aproximação: usa a **meta** (SGS 432), e não a Selic efetiva (SGS 11), e compõe por **dia corrido**, e não pelos 252 dias úteis do Banco Central (a Silver não tem calendário de dias úteis). O número fica um pouco acima da Selic efetiva publicada;
  - se a pergunta passar a ser "quanto rendeu um investimento na Selic", a fonte muda para a Selic efetiva, e esta decisão é revista.
- **Descartadas:** a meta no fim do mês (mistura uma taxa de agora com a inflação passada); as duas colunas (mais do que a pergunta pede).

### GD3. O juro real é o de Fisher *(decidido em 06/12/2026)*
- **Regra:** juro real = `(1 + selic) / (1 + ipca) − 1`, calculado com a Selic e o IPCA **antes** de arredondar.
- **Motivo:** é o ganho real de verdade. Medido em 06/12/2026: a subtração simples `selic − ipca` erra até 0,49 p.p. em algum mês.
- **Critério de aceite:** a GC3 e a GC5 recalculam o juro real com a mesma fórmula, também a partir das taxas **sem** arredondar. Conferido em 06/12/2026: recalcular a partir das taxas já arredondadas da tabela das Fontes dá −5.0394 em 2021, contra −5.0393 calculado antes de arredondar. Nos outros anos conferidos (2015, 2020 e 2025), dá igual.
- **Descartada:** a subtração simples, que superestima o juro real quando as taxas são altas.

### GD4. Cada dia vale 1/dias do ano *(decidido em 06/12/2026)*
- **Regra:** na composição da Selic, o dia d vale `(1 + taxa_aa/100) ^ (1 / dias do ano de d)`, com 366 num ano bissexto e 365 nos outros.
- **Motivo:** um ano civil inteiro com a taxa constante dá exatamente a taxa. Medido em 06/12/2026: contra o expoente fixo 1/365, a diferença é de no máximo 0,04 p.p., e nenhum mês muda de sinal.
- **Critério de aceite:** com a taxa constante o ano inteiro, `selic_ano_pct` é igual à taxa. *Hoje não há um ano assim (a meta mudou em todos); fica como regra para um teste, se houver spec de testes.*
- **Descartada:** 1/365 fixo (uma janela com 29/02 conta 366/365 da taxa).

### GD5. Taxas em DECIMAL(8,4), em % *(decidido em 06/12/2026)*
- **Regra:** toda taxa é gravada em %, multiplicada por 100, arredondada a 4 casas com `round` (meio para cima) e convertida para `DECIMAL(8,4)`. Ex.: 14.4138 = 14,4138%. A unidade fica no nome (`_pct`).
- **Motivo:** o cálculo usa `exp` e `ln`, que dão DOUBLE. Com 4 casas, as conferências comparam exato, e a tela arredonda para 2. Medido em 06/12/2026: `CAST(round(0.1441384 * 100, 4) AS DECIMAL(8,4))` dá `14.4138`, do tipo `decimal(8,4)`.
- **Limite:** comporta até ±9.999,9999%.
- **Descartadas:** DECIMAL(6,2) (arredonda o derivado); DOUBLE em fração (conferência com tolerância, e quem lê multiplica por 100).

### GD6. A anual é o ano fechado e os meses positivos *(decidido em 06/12/2026)*
- **Regra:** cada linha da anual traz, para o ano A: a Selic e o IPCA acumulados de janeiro a dezembro de A, o juro real do ano (Fisher), e quantos dos 12 meses de A têm `juro_real_positivo = true` na mensal.
- **Por definição**, a janela de janeiro a dezembro é a janela de 12 meses de dezembro. Por isso a linha do ano é igual à linha de dezembro da mensal (GC3).
- **Atenção na leitura:** `meses_juro_real_positivo` conta meses cuja janela de 12 meses olha para trás, até o ano anterior. Não é "meses do ano em que a Selic do mês ganhou do IPCA do mês". Isso vai no comentário da coluna.
- **Critério de aceite:** a soma de `meses_juro_real_positivo` = a contagem de `juro_real_positivo` na mensal, nos anos da anual (GC4): **110** em 06/12/2026.

### GD7. A marca da R4 aparece na mensal *(decidido em 06/12/2026)*
- **Regra:** a coluna `tem_valor_fora_da_faixa` (BOOLEAN) é true quando algum dia da Selic ou algum mês do IPCA da janela tem `fora_da_faixa_medida = true` na Silver. A Gold **não filtra**: só mostra.
- **Motivo:** a spec da Silver decidiu que um extremo novo pode ser real (a meta Selic chegou a 26,50% em 2003) e deixou para a Gold mostrar a marca.
- **Critério de aceite:** a GC6 recalcula a marca da Silver: igual em todas as linhas. Em 06/12/2026, 0 linhas com true.

### GD8. Um notebook só de SQL *(decidido em 06/12/2026; herdado do CLAUDE.md)*
- **Regra:** `notebooks/gold_juro_real.sql`, em formato source do Databricks (`-- Databricks notebook source`, células separadas por `-- COMMAND ----------`), com uma célula Markdown no topo citando GD1 a GD11. As conferências são `SELECT`s que chamam `raise_error` quando falham, o que deixa a execução vermelha.
- **A definição do cálculo é uma só:** uma view temporária `calculo_mensal`, lida da Silver, com a janela, a Selic, o IPCA, o juro real e a marca de cada mês. As duas tabelas são `SELECT`s sobre ela. As conferências que "fecham com a Silver" (GC2, GC5 e GC6) recalculam da Silver por outro caminho, e não pela view.
- **Ordem do notebook:**
  1. a célula Markdown;
  2. a pré-condição: as duas tabelas da Silver existem e têm pelo menos 1 linha (antes de criar qualquer coisa);
  3. `CREATE SCHEMA IF NOT EXISTS juro_real.gold`;
  4. a view `calculo_mensal`;
  5. `CREATE OR REPLACE TABLE juro_real.gold.juro_real_mensal ... AS SELECT`;
  6. `CREATE OR REPLACE TABLE juro_real.gold.juro_real_anual ... AS SELECT`;
  7. as conferências GC1 a GC6, num `SELECT` só, que junta todas as falhas numa mensagem;
  8. a linha final de sucesso.
- **Motivo:** o CLAUDE.md manda a regra de negócio morar só no SQL, num notebook que se lê de cima a baixo. Medido em 06/12/2026: `raise_error` e `assert_true` param a execução com a mensagem.
- **Custo aceito:** a saída é a das células de SQL (tabelas de resultado), e não as linhas `OK:` impressas da Bronze e da Silver.
- **Hipótese (não medida, provada pela execução 1):** `CREATE OR REPLACE TABLE t (coluna COMMENT '...', ...) COMMENT '...' AS SELECT ...` aceita comentário de coluna sem o tipo. Se não aceitar, a IA que implementa avisa, e a decisão volta para esta spec.

### GD9. Período: de jan/2015 ao último mês completo *(decidido em 06/12/2026)*
- **Regra:**
  - a mensal começa em **jan/2015**, fixo no SQL (a pergunta começa em 2015) e termina no **último mês completo**: o maior mês M que tem o IPCA de M na Silver e a Selic do último dia de M;
  - os meses do meio não são filtrados: se um deles não tiver a janela completa, a GC2 fica vermelha (nada some em silêncio);
  - a anual leva os anos de 2015 em diante cujo dezembro está na mensal.
- **Motivo:** quando a Bronze e a Silver ganharem 2026, a Gold cresce sozinha, sem mudar o SQL. A Silver começa em jan/2014, e a 1ª janela completa seria dez/2014, fora da pergunta.
- **Critério de aceite (06/12/2026):** a mensal tem **132** linhas (01/2015 a 12/2025), e a anual **11** (2015 a 2025).
- **Descartadas:** as duas pontas fixas (um ano novo exigiria mudar o SQL); toda janela completa (dez/2014 fica fora da pergunta, e não há anual de 2014).

### GD10. Nomes *(decidido em 06/12/2026)*
- **Regra:** a janela e a unidade ficam no nome (`_12m`, `_ano`, `_pct`), e o mesmo conceito tem o mesmo nome nas duas tabelas. Os nomes estão na seção "Contrato".
- **Descartada:** nomes curtos (`selic`, `ipca`), que na tela não dizem a janela nem a unidade.

### GD11. Conferências, depois da escrita *(decidido em 06/12/2026; herdado do CLAUDE.md)*
- **Regra:** todas comparam com a Silver recalculada ou com a outra Gold, nunca com um número fixo. Rodam num `SELECT` só, depois das duas tabelas; todas as falhas aparecem juntas numa mensagem do `raise_error`, e qualquer falha deixa a execução vermelha.

| | Conferência | O que pega |
|---|---|---|
| GC1 | a mensal tem pelo menos 1 linha e uma linha por mês (linhas = meses distintos) = os meses do IPCA na Silver de jan/2015 ao último mês completo; a anual tem pelo menos 1 linha e uma por ano = os anos com dezembro na mensal. **A soma contra a Silver (requisito 6):** somando as linhas da anual, os meses cobertos (12 por ano) = os meses do IPCA na Silver nesses anos, e os dias cobertos (os dias do calendário de cada ano) = os dias da Selic na Silver nesses anos | Gold vazia, mês perdido ou repetido, período errado, ano incompleto na Silver |
| GC2 | para cada mês da mensal, recalculado da Silver: 12 meses de IPCA entre M − 11 e M, e dias da Selic na janela = dias do calendário da janela | janela incompleta, buraco na Silver |
| GC3 | cada linha da anual = a linha de dezembro do mesmo ano na mensal, nas três taxas, exato | a anual calculada por outra regra ou desatualizada |
| GC4 | a soma de `meses_juro_real_positivo` da anual = a contagem de `juro_real_positivo` na mensal nos mesmos anos, e cada ano tem de 0 a 12 | contagem errada na anual |
| GC5 | o IPCA e a Selic de cada ano, recalculados direto da Silver agrupando por ano (produto dos 12 meses; composição dos dias do ano), e o juro real de Fisher com eles = os da anual, exato depois do arredondamento da GD5 | erro de fórmula ou de janela na view |
| GC6 | `tem_valor_fora_da_faixa` recalculado da Silver = o da mensal, em todas as linhas | marca perdida |

- **A soma da GC1 (acrescentada em 06/12/2026):** o requisito 6 do projeto pede "uma conferência da soma contra a Silver", e o desafio 3 do curso diz "as Gold somam o mesmo que a Silver filtrada". Medido na Silver em 06/12/2026, de 2015 a 2025: **132** meses do IPCA (11 × 12) e **4.018** dias da Selic, igual aos 4.018 dias do calendário de 01/01/2015 a 31/12/2025 (8 × 365 + 3 × 366).
- **Medido em 06/12/2026 para a GC5:** recalculando por `GROUP BY` ano, a diferença para a janela de dezembro foi 0 no IPCA e até 4,4 × 10⁻¹⁶ na Selic, antes de arredondar. Depois do arredondamento a 4 casas, **0 de 11 anos diferem**.
- **Limite da GC5:** a soma em outra ordem pode, num ano novo, cair exatamente na fronteira de um arredondamento e diferir na 4ª casa. Se a GC5 ficar vermelha só por 0,0001, a IA ou o usuário param e voltam a esta spec (uma tolerância de 0,0001 vira uma exceção declarada), em vez de ajustar a conferência na hora.
- **Correção de uma falha:** achar a causa (na Silver ou no SQL) e rodar de novo. A Gold é recriada inteira a cada execução, e não tem memória à parte.

#### Contrato

**`juro_real.gold.juro_real_mensal`**

Comentário da tabela:
> Grão: 1 linha por mês (mes = dia 01), de jan/2015 ao último mês com 12 meses completos na Silver. Pergunta: a Selic pagou acima da inflação? Compara a meta Selic acumulada nos 12 meses que terminam no mês com o IPCA acumulado nos mesmos 12 meses, e dá o juro real pela fórmula de Fisher. Taxas em %, com 4 casas. A Selic é uma aproximação: a meta composta por dia corrido, e não a Selic efetiva. Lida de juro_real.silver.selic_meta e juro_real.silver.ipca; recriada a cada execução.

| Coluna | Tipo | Comentário |
|---|---|---|
| `mes` | DATE | Mês de referência, no dia 01. A janela de 12 meses vai de mes − 11 meses até mes, inclusive. |
| `selic_12m_pct` | DECIMAL(8,4) | Meta Selic acumulada nos 12 meses da janela, em % (14.4138 = 14,4138%). Cada dia vale (1 + taxa_aa/100) elevado a 1/dias do ano. Não é a Selic efetiva (SGS 11). |
| `ipca_12m_pct` | DECIMAL(8,4) | IPCA acumulado nos 12 meses da janela, em %: o produto de (1 + variacao_mensal/100), menos 1. |
| `juro_real_12m_pct` | DECIMAL(8,4) | Juro real nos 12 meses da janela, em %, pela fórmula de Fisher: (1 + Selic) / (1 + IPCA) − 1, calculado antes de arredondar. |
| `juro_real_positivo` | BOOLEAN | true quando juro_real_12m_pct > 0: a Selic pagou acima da inflação nos 12 meses. Zero conta como false. |
| `tem_valor_fora_da_faixa` | BOOLEAN | true quando algum dia da Selic ou mês do IPCA da janela está marcado em fora_da_faixa_medida na Silver. É uma marca para olhar: o mês não é filtrado. |

**`juro_real.gold.juro_real_anual`**

Comentário da tabela:
> Grão: 1 linha por ano civil, de 2015 ao último ano com dezembro em juro_real_mensal. Pergunta: em cada ano, a Selic pagou acima da inflação, e em quantos meses? Selic e IPCA acumulados de janeiro a dezembro (iguais à linha de dezembro de juro_real_mensal) e o juro real de Fisher, em %, com 4 casas. Lida da Silver pela mesma definição da mensal; recriada a cada execução.

| Coluna | Tipo | Comentário |
|---|---|---|
| `ano` | INT | Ano civil. A janela vai de 01/01 a 31/12. |
| `selic_ano_pct` | DECIMAL(8,4) | Meta Selic acumulada de janeiro a dezembro, em %, composta por dia corrido. Não é a Selic efetiva (SGS 11). |
| `ipca_ano_pct` | DECIMAL(8,4) | IPCA acumulado de janeiro a dezembro, em %. |
| `juro_real_ano_pct` | DECIMAL(8,4) | Juro real do ano, em %, pela fórmula de Fisher, calculado antes de arredondar. |
| `meses_juro_real_positivo` | INT | Quantos dos 12 meses do ano têm juro_real_positivo = true em juro_real_mensal. Cada mês olha os 12 meses anteriores, então conta também a Selic e o IPCA do ano anterior. De 0 a 12. |

- **Comentários de coluna:** o CLAUDE.md só exige o comentário da tabela na Gold, com o grão na primeira frase. Os comentários de coluna foram **acrescentados na montagem desta spec** e aceitos pelo usuário em 06/12/2026, porque o consumo lê a Gold e precisa da unidade e da janela de cada número. Critério de aceite: no catálogo, nenhuma coluna das duas tabelas sem comentário.

## Rodar de novo

A Gold é **recriada** a cada execução (`CREATE OR REPLACE TABLE`): é pequena e derivada (*herdado do CLAUDE.md*). A tabela nunca deixa de existir no meio da troca.

| Situação | O que acontece | Critério de aceite |
|---|---|---|
| Nada mudou | as duas tabelas são recriadas com o mesmo conteúdo | 132 e 11 linhas, 110 positivos, GC1–GC6 OK; uma versão nova `CREATE OR REPLACE TABLE AS SELECT` no `DESCRIBE HISTORY` de cada tabela |
| A Silver ganhou um ano (por exemplo, 2026) | o último mês completo avança sozinho (GD9) | 144 e 12 linhas, GC1–GC6 OK, sem mudar o SQL |
| A Silver revisou um valor | a Gold recriada já traz o valor novo | GC1–GC6 OK |
| A execução anterior falhou entre as duas tabelas | a mensal é nova e a anual, velha | a nova execução recria as duas: GC1–GC6 OK. Enquanto isso, a GC3 e a GC4 da execução que falhou ficariam vermelhas se a Silver tivesse mudado |
| As conferências falharam | as tabelas já foram recriadas, com o erro | achar a causa e rodar de novo; o consumo pode ler a tabela errada até lá (limite declarado) |
| Uma tabela da Gold foi apagada | o `CREATE OR REPLACE` recria | igual a "nada mudou" |
| A Silver está vazia ou não existe | a pré-condição para antes de criar o schema | execução vermelha; nada é criado nem recriado |
| Duas execuções ao mesmo tempo | impedido pelo `max_concurrent_runs: 1` do Job (à mão, não rode duas) | uma só execução por vez |

## Como a execução termina

- **Regra:** o sucesso só aparece depois das duas tabelas e de todas as conferências, com números lidos do banco. A falha diz o que se esperava e o que se achou, e termina vermelha.
- **Sucesso:** a última célula mostra uma tabela de 1 linha e 1 coluna, `resultado`, com o texto:
```
OK: juro_real.gold.juro_real_mensal com 132 meses (01/2015 a 12/2025), 110 com juro real positivo; juro_real.gold.juro_real_anual com 11 anos (2015 a 2025); GC1 a GC6 conferidas
```
  Os números saem de `count(*)`, `count_if`, `min` e `max` das próprias tabelas, com milhar com ponto quando passar de 999.
- **O que mais aparece, declarado:**
  - a célula Markdown, formatada, no topo;
  - a tabela de resultado que o Databricks mostra para cada `CREATE` (por exemplo, `num_affected_rows` e `num_inserted_rows` nos dois `CREATE OR REPLACE TABLE ... AS SELECT`). *O formato exato não foi medido; o da execução 1 fica declarado aqui depois;*
  - as células de pré-condição e de conferência não mostram nada quando passam (ou uma tabela vazia, conforme o Databricks).
- **Critério de aceite:** a linha `OK: juro_real.gold` aparece uma vez só, na última célula, e só quando GC1 a GC6 passam. Numa execução vermelha, a última célula não roda.

## Mensagens de falha

- **Regras:** cada mensagem diz o esperado e o achado; as partes são separadas por ` | `, porque o `raise_error` leva uma linha só; nenhum valor esperado é fixo no texto.
- Os valores dos exemplos são ilustrativos.

**Pré-condição:**
```
Silver não está pronta para a Gold: juro_real.silver.ipca vazia | juro_real.silver.selic_meta vazia
```
Uma tabela que não existe aparece como o próprio erro do Spark (`TABLE_OR_VIEW_NOT_FOUND`).

**Conferências:** todas juntas, na ordem GC1 a GC6.
```
3 falha(s) na conferência da Gold: GC1 mensal 131 linhas, esperado 132 (meses do IPCA na Silver de 01/2015 a 12/2025) | GC3 anual 2022 difere da mensal 12/2022: selic 12.5378 x 12.5379 | GC6 tem_valor_fora_da_faixa difere da Silver em 2 meses (ex.: 03/2020)
```

## Entrega

- A IA que implementa:
  - não acrescenta requisito e pergunta se algo estiver ambíguo;
  - escreve as suposições no fim desta spec;
  - nunca roda nada no workspace real;
  - entrega os comandos que o usuário roda: uma execução e uma segunda, seguida.
- Quando uma conferência não pega o erro que deveria pegar, ela para e avisa, em vez de ajustar uma à outra. O mesmo vale para a hipótese da GD8.
- **Artefatos, na ordem:**
  1. `notebooks/gold_juro_real.sql`, com a célula Markdown no topo citando GD1 a GD11;
  2. a seção da Gold no `README.md`: as duas perguntas, o grão, as colunas, as decisões com os motivos medidos, as conferências, as contagens e as limitações (a Selic aproximada);
  3. a seção da Gold no `ARQUITETURA.md`.

  Um commit por passo.
- **Como o usuário roda:** depois do Pull no Git folder, abre `notebooks/gold_juro_real` no próprio Git folder, liga o serverless e roda tudo (**Run all**). Não há parâmetro. Rodar um notebook não muda o arquivo do repositório, então não vira mudança pendente. Depois, roda tudo de novo, para a 2ª execução.

## Suposições da spec

- O IPCA de cada ano bate com o IPCA anual do IBGE (gabarito externo, não medido aqui).
- `CREATE OR REPLACE TABLE ... (coluna COMMENT '...') ... AS SELECT` aceita comentário de coluna sem tipo (GD8; provado pela execução 1).
- O formato da tabela de resultado de um `CREATE ... AS SELECT` no Databricks não foi medido (Como a execução termina).

## Fica para a spec do consumo (dashboard)

- A tela lê só a Gold e não calcula: todo número sai pronto de uma das duas tabelas.
- Sugestões de leitura, a decidir lá: uma linha do tempo de `juro_real_12m_pct` com o zero marcado; barras por ano de `juro_real_ano_pct`; e o rótulo dizendo "Selic: meta acumulada, aproximação".

## Fica para a spec do Job (bundle)

- A task da Gold depende das duas Silvers (`depends_on`) e roda por último.
- Uma Gold vazia deixa o Job vermelho: a GC1 já exige pelo menos 1 linha em cada tabela, então a própria task da Gold é a tarefa final.
- `max_concurrent_runs: 1`.
- A Gold não tem parâmetro.

## Suposições da implementação (a revisar)

(vazia)
