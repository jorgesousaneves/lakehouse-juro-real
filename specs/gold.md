# Spec da Gold: juro real (SGS do Banco Central)

**Situação em 06/12/2026: implementada (`notebooks/gold_juro_real.sql`) e provada pelas execuções 1 e 2 (ver "Execuções provadas").** As decisões GD1 a GD11 foram tomadas uma por uma e medidas na Silver em 06/12/2026, pela CLI, com consultas só de leitura. As regras marcadas *herdado do CLAUDE.md* são as práticas da camada Gold, que valem sem rediscussão.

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
- **Motivo:** mede o que a Selic "pagou" de fato no mesmo período da inflação. Medido em 06/12/2026 nos 132 meses: com a meta do fim do mês no lugar, o juro real seria positivo em 112 meses, e não em 110; o sinal mudaria em 8 meses (jul–set/2020, e fev–mar e mai–jul/2022; abril de 2022 não muda), com até 4,69 p.p. de diferença. A conta fecha: 3 meses de 2020 deixariam de ser positivos e 5 de 2022 passariam a ser, 110 − 3 + 5 = 112 (meses medidos de novo em 06/12/2026, a partir da pergunta P9 da implementação). Em 2022, a meta do fim do mês diria "positivo" quando quem aplicou na Selic dos 12 meses perdeu para a inflação.
- **Critério de aceite:** a GC2 confere, em cada linha, que a janela tem 12 meses de IPCA e todos os dias do calendário na Selic.
- **Limites:**
  - é uma aproximação: usa a **meta** (SGS 432), e não a Selic efetiva (SGS 11), e compõe por **dia corrido**, e não pelos 252 dias úteis do Banco Central (a Silver não tem calendário de dias úteis). O número fica um pouco acima da Selic efetiva publicada;
  - se a pergunta passar a ser "quanto rendeu um investimento na Selic", a fonte muda para a Selic efetiva, e esta decisão é revista.
- **Descartadas:** a meta no fim do mês (mistura uma taxa de agora com a inflação passada); as duas colunas (mais do que a pergunta pede).

### GD3. O juro real é o de Fisher *(decidido em 06/12/2026)*
- **Regra:** juro real = `(1 + selic) / (1 + ipca) − 1`, calculado com a Selic e o IPCA **antes** de arredondar.
- **Motivo:** é o ganho real de verdade. Medido em 06/12/2026: a subtração simples `selic − ipca` erra até 0,49 p.p. em algum mês.
- **Critério de aceite:** a GC3 e a GC5 recalculam o juro real com a mesma fórmula, também a partir das taxas **sem** arredondar. Conferido em 06/12/2026: recalcular a partir das taxas já arredondadas da tabela das Fontes dá −5.0394 em 2021, contra −5.0393 calculado antes de arredondar. Nos outros anos conferidos (2015, 2020 e 2025), dá igual.
- **`juro_real_positivo` sai da coluna já arredondada** (P1 da implementação, decidido em 06/12/2026): é true quando `juro_real_12m_pct` (4 casas) > 0, como diz o comentário da coluna, e bate com o número que quem lê vê. Medido em 06/12/2026: o menor juro real em módulo nos 132 meses é 0,4475%, e as duas bases (arredondada e não arredondada) dão 110 positivos. **Limite:** um juro real entre 0 e 0,00005% conta como false; se isso acontecer, a coluna mostra 0.0000, e o false é coerente com ela.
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
- **Critério de aceite:** em cada ano, `meses_juro_real_positivo` = a contagem de `juro_real_positivo` na mensal naquele ano (GC4); a soma dá **110** em 06/12/2026.

### GD7. A marca da R4 aparece na mensal *(decidido em 06/12/2026)*
- **Regra:** a coluna `tem_valor_fora_da_faixa` (BOOLEAN) é true quando algum dia da Selic ou algum mês do IPCA da janela tem `fora_da_faixa_medida = true` na Silver. A Gold **não filtra**: só mostra.
- **Motivo:** a spec da Silver decidiu que um extremo novo pode ser real (a meta Selic chegou a 26,50% em 2003) e deixou para a Gold mostrar a marca.
- **Critério de aceite:** a GC6 recalcula a marca da Silver: igual em todas as linhas. Em 06/12/2026, 0 linhas com true.

### GD8. Um notebook só de SQL *(decidido em 06/12/2026; herdado do CLAUDE.md)*
- **Regra:** `notebooks/gold_juro_real.sql`, em formato source do Databricks (`-- Databricks notebook source`, células separadas por `-- COMMAND ----------`), com uma célula Markdown no topo citando GD1 a GD11. As conferências são `SELECT`s que chamam `raise_error` quando falham, o que deixa a execução vermelha.
- **A definição do cálculo é uma só:** uma view temporária `calculo_mensal`, lida da Silver, com a janela, a Selic, o IPCA, o juro real e a marca de cada mês. As duas tabelas são `SELECT`s sobre ela. As conferências que "fecham com a Silver" (GC2, GC5 e GC6) recalculam da Silver por outro caminho, e não pela view.
- **Ordem do notebook:**
  1. a célula Markdown;
  2. `SET spark.sql.ansi.enabled = true` (P6 da implementação, decidido em 06/12/2026, igual à SV2 da Silver). **Motivo:** o ANSI já vem ligado no serverless (medido em 05/12/2026), mas sem ele um `CAST` para `DECIMAL(8,4)` que estoura vira nulo, e um nulo comparado com `<>` não conta como diferença numa conferência: a GC5 passaria calada. O fuso não é configurado, porque a Gold só usa DATE;
  3. a pré-condição: as duas tabelas da Silver existem e têm pelo menos 1 linha (antes de criar qualquer coisa);
  4. `CREATE SCHEMA IF NOT EXISTS juro_real.gold`;
  5. a view `calculo_mensal`;
  6. `CREATE OR REPLACE TABLE juro_real.gold.juro_real_mensal ... AS SELECT` e, na célula seguinte, um `ALTER TABLE` com os comentários das 6 colunas;
  7. `CREATE OR REPLACE TABLE juro_real.gold.juro_real_anual ... AS SELECT` e, na célula seguinte, um `ALTER TABLE` com os comentários das 5 colunas;
  8. as conferências GC1 a GC6, num `SELECT` só, que junta todas as falhas numa mensagem;
  9. a linha final de sucesso.
- **Motivo:** o CLAUDE.md manda a regra de negócio morar só no SQL, num notebook que se lê de cima a baixo. Medido em 06/12/2026: `raise_error` e `assert_true` param a execução com a mensagem.
- **Custo aceito:** a saída é a das células de SQL (tabelas de resultado), e não as linhas `OK:` impressas da Bronze e da Silver.
- **Comentários de coluna (P3 da implementação, medido e decidido em 06/12/2026):** a hipótese de que o `CREATE OR REPLACE TABLE ... AS SELECT` aceita uma lista de colunas com `COMMENT` é **falsa**. Medido no serverless, em `workspace.default`:
  - `CREATE OR REPLACE TABLE t (x COMMENT 'coluna x') COMMENT 'medicao' AS SELECT 1 AS x` dá `PARSE_SYNTAX_ERROR` (*extra input 'coluna x'*);
  - `CREATE OR REPLACE TABLE t (x INT COMMENT 'coluna x') COMMENT 'medicao' AS SELECT 1 AS x` dá *Operation not allowed: Schema may not be specified in a Replace Table As Select (RTAS) statement*;
  - nenhuma tabela foi criada.

  **Decisão:** cada tabela é `CREATE OR REPLACE TABLE ... COMMENT '...' AS SELECT` (os dados trocam de uma vez, como o curso pede), e logo depois os comentários de coluna entram por `ALTER TABLE ... ALTER COLUMN ... COMMENT`. **Custo aceito:** a cada execução, a tabela fica um instante sem comentário de coluna, e o histórico ganha as versões dos `ALTER`.
  - **Um `ALTER` por tabela, com todas as colunas** (medido em 06/12/2026, em `workspace.default`, tabela apagada depois): `ALTER TABLE t ALTER COLUMN x COMMENT 'coluna x', y COMMENT 'coluna y'` respondeu `OK`, e o `information_schema.columns` mostrou os dois comentários. Os textos são os da seção "Contrato".
  - **Provado pelas execuções 1 e 2 (06/12/2026):** cada execução cria **2 versões** em cada tabela, a `CREATE OR REPLACE TABLE AS SELECT` e uma `CHANGE COLUMNS` (o `ALTER` com todas as colunas é uma versão só). Depois da execução 2, os 13 comentários estão no catálogo, iguais ao Contrato. *Não observado:* se, entre o CTAS e o `ALTER`, os comentários da execução anterior somem; não muda o código, porque o `ALTER` roda em toda execução.
  - **Descartadas:** a tabela declarada com tipo e comentário mais um `INSERT` (fica vazia entre os dois comandos, e vazia de vez se o `INSERT` falhar); só o comentário da tabela (o consumo perde a unidade e a janela de cada coluna).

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
| GC4 | **em cada ano** da anual, `meses_juro_real_positivo` = a contagem de `juro_real_positivo` na mensal naquele ano, e cada ano tem de 0 a 12 | contagem errada na anual, mesmo quando dois erros se compensam no total |
| GC5 | para **cada mês** da mensal, a Selic e o IPCA recalculados direto da Silver por outro caminho (uma subconsulta por mês sobre os dias e os meses da janela, sem a view `calculo_mensal` e sem função de janela), o juro real de Fisher com eles e o `juro_real_positivo` desse juro arredondado = os da mensal, exato depois do arredondamento da GD5. A anual fica coberta pela GC3, que a amarra a dezembro | erro de fórmula ou de janela na view, em qualquer mês; sinal errado |
| GC6 | `tem_valor_fora_da_faixa` recalculado da Silver = o da mensal, em todas as linhas | marca perdida |

- **A soma da GC1 (acrescentada em 06/12/2026):** o requisito 6 do projeto pede "uma conferência da soma contra a Silver", e o desafio 3 do curso diz "as Gold somam o mesmo que a Silver filtrada". Medido na Silver em 06/12/2026, de 2015 a 2025: **132** meses do IPCA (11 × 12) e **4.018** dias da Selic, igual aos 4.018 dias do calendário de 01/01/2015 a 31/12/2025 (8 × 365 + 3 × 366).
- **A GC5 passou dos 11 anos para os 132 meses** (P2 da implementação, decidido em 06/12/2026): recalculando só os anos, um erro de janela de janeiro a novembro passava sem nenhuma conferência vermelha.
- **Medido em 06/12/2026 para a GC5:** recalculando cada mês por uma subconsulta direto na Silver, contra a soma por função de janela sobre os totais do mês, **0 de 132 meses diferem** depois do arredondamento a 4 casas (Selic, IPCA e juro real); a maior diferença antes de arredondar foi de 1,3 × 10⁻¹³ p.p. no juro real. Antes, por `GROUP BY` ano: 0 de 11 anos diferiam.
- **Limite da GC5:** a soma em outra ordem pode, num mês novo, cair exatamente na fronteira de um arredondamento e diferir na 4ª casa. Se a GC5 ficar vermelha só por 0,0001, a IA ou o usuário param e voltam a esta spec (uma tolerância de 0,0001 vira uma exceção declarada), em vez de ajustar a conferência na hora.
- **A GC4 passou do total para ano a ano** (decidido em 06/12/2026, na revisão do notebook): medido em 06/12/2026, numa cópia da anual com 2020 = 10 (o certo é 9) e 2022 = 4 (o certo é 5), a GC4 pelo total (110 = 110) e as outras cinco passaram. A soma contra a Silver continua na GC1.
- **Quebras provadas em 06/12/2026, na revisão** (o SQL das células do notebook, com as tabelas da Gold trocadas por CTEs sobre a Silver, só leitura): sobre o dado certo, 0 falhas; numa cópia com a mensal ganhando 01/2026, a Selic de 05/2022 + 0,0001, a marca de 01/2016 em true, o IPCA da anual 2023 − 0,0001 e 2022 com 4 meses positivos, as seis conferências ficaram vermelhas, cada uma com a sua parte.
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

- **Comentários de coluna:** o CLAUDE.md só exige o comentário da tabela na Gold, com o grão na primeira frase. Os comentários de coluna foram **acrescentados na montagem desta spec** e aceitos pelo usuário em 06/12/2026, porque o consumo lê a Gold e precisa da unidade e da janela de cada número. Critério de aceite: no catálogo, nenhuma coluna das duas tabelas sem comentário. **Conferido uma vez, pela CLI em somente leitura, depois da execução 1** (P7 da implementação, decidido em 06/12/2026), com a consulta no `information_schema.columns` e o resultado anotados aqui. **Resultado (06/12/2026, depois da execução 1 e de novo depois da execução 2):** as 11 colunas e as 2 tabelas têm comentário, e os 13 textos são iguais, letra por letra, aos desta seção; os tipos são os do Contrato. Não é conferência do notebook: os comentários são texto fixo nos `ALTER` da GD8, e um `ALTER` que falha deixa a execução vermelha. **Limite:** uma coluna que ficou sem o seu `ALTER` no código não deixa nada vermelho; quem pega é a conferência pela CLI depois da execução 1, e depois de cada mudança nas colunas.

### Detalhes da implementação *(06/12/2026)*

Vieram das suposições S1 a S18 da IA que implementou o notebook; foram lidas contra o código na revisão e viraram texto da spec (decidido pelo usuário em 06/12/2026). I11 foi ajustada para a GC4 ano a ano.

- I1. A view `calculo_mensal` (célula do passo 5) já guarda as colunas finais, em `DECIMAL(8,4)`; o Fisher é calculado dentro dela, a partir dos fatores `double` sem arredondar.
- I2. A composição usa `exp(sum(ln(1 + taxa_aa/100) / dias do ano))` e o IPCA usa `exp(sum(ln(1 + variacao_mensal/100)))`, com o valor em `DOUBLE` (`CAST`). Os dias do ano saem de `dayofyear(make_date(ano, 12, 31))`. A GD5 cita `exp` e `ln`.
- I3. `ano` e `meses_juro_real_positivo` levam `CAST ... AS INT`.
- I4. A pré-condição e as conferências são `SELECT raise_error(...) FROM (...) WHERE mensagem IS NOT NULL` (ou `<> ''`): quando passam, a tabela de resultado vem vazia. As partes ficam em `concat_ws(' | ', ...)`.
- I5. A GC1 recalcula o último mês completo e os meses esperados direto da Silver (CTE `ultimo`), e não pela view. Ela compara contagens, como a spec descreve; não compara o conjunto dos meses.
- I6. Uma instrução SQL por célula. Os passos 6 e 7 da GD8 são duas células cada (o `CREATE OR REPLACE TABLE` e o `ALTER TABLE`).
- I7. Milhar com ponto: `translate(format_number(n, 0), ',', '.')`. Nas conferências, só na soma de dias da GC1 (o exemplo da spec mostra `4.017`); na linha final, em todos os números. Datas: `date_format(..., 'MM/yyyy')`.
- I8. A anual é o `SELECT` das linhas de dezembro da view, com os meses positivos contados por `count(CASE WHEN juro_real_positivo THEN 1 END) OVER (PARTITION BY year(mes))`. Sem `ELSE`, para só contar o `true`.
- I9. A view usa `LEFT JOIN` nas janelas: um mês sem dias ou sem meses na janela continua na view, com valor nulo, e a GC2 fica vermelha. Com `JOIN`, o mês sumiria em silêncio.
- I10. Toda conferência é null-safe (`<=>`), e as mensagens usam `concat_ws('', ...)`: um `concat` com um nulo daria nulo e esconderia a falha.
- I11. Mensagens que a spec não exemplifica: a GC1 acrescenta ` (N meses distintos)` ou ` (N anos distintos)` quando há repetição; as quatro partes da GC1 (mensal, anual, soma de meses, soma de dias) são separadas por ` | ` dentro da parte da GC1; a GC3 mostra `anual x mensal` (ou `ausente`); a GC5 mostra `mensal x recalculada`; a GC4 mostra `GC4 anual A: N meses positivos x M na mensal` e, fora da faixa, `GC4 ano A com N meses (esperado de 0 a 12)`; a GC6 escreve sempre `meses`.
- I12. O "primeiro caso" é o menor mês (GC2, GC5) ou o menor ano (GC3, GC4), por `min_by`. O `N` de "N falha(s)" conta as conferências cuja parte não é nula.
- I13. A GC2 usa o número 12 (a janela de 12 meses é a definição da GD2, e não um número medido) e o calendário calculado por `datediff`.
- I14. A GC2 e a GC6 contam por `LEFT JOIN` + `GROUP BY` (e não por subconsulta correlacionada com `count`); a GC5 usa subconsultas correlacionadas por mês, como a GD11 manda, com os limites da janela (`ini` e `fim`) como colunas da consulta de fora.
- I15. Os `CREATE OR REPLACE TABLE ... AS SELECT` levam `ORDER BY mes` e `ORDER BY ano`, só para a tabela sair em ordem.
- I16. A view é criada com `CREATE OR REPLACE TEMPORARY VIEW`.
- I17. As conferências leem as duas tabelas da Gold pelo nome completo, e a Silver pelo nome completo; nenhuma lê a view.
- I18. A hipótese de a GD5 (`CAST(round(x, 4) AS DECIMAL(8,4))`) valer para a `round` sobre um `DOUBLE` de `exp`/`ln` vem da medição do exemplo; a execução 1 prova para os 132 meses.

## Rodar de novo

A Gold é **recriada** a cada execução (`CREATE OR REPLACE TABLE`): é pequena e derivada (*herdado do CLAUDE.md*). A tabela nunca deixa de existir no meio da troca.

| Situação | O que acontece | Critério de aceite |
|---|---|---|
| Nada mudou | as duas tabelas são recriadas com o mesmo conteúdo | 132 e 11 linhas, 110 positivos, GC1–GC6 OK; uma versão nova `CREATE OR REPLACE TABLE AS SELECT` no `DESCRIBE HISTORY` de cada tabela, seguida de uma `CHANGE COLUMNS` (2 versões por execução, medido em 06/12/2026, GD8) |
| A Silver ganhou um ano (por exemplo, 2026) | o último mês completo avança sozinho (GD9) | 144 e 12 linhas, GC1–GC6 OK, sem mudar o SQL |
| A Silver revisou um valor | a Gold recriada já traz o valor novo | GC1–GC6 OK |
| A execução anterior falhou entre as duas tabelas | a mensal é nova e a anual, velha | a nova execução recria as duas: GC1–GC6 OK. Enquanto isso, a GC3 e a GC4 da execução que falhou ficariam vermelhas se a Silver tivesse mudado |
| As conferências falharam | as tabelas já foram recriadas, com o erro | achar a causa e rodar de novo; o consumo pode ler a tabela errada até lá (limite declarado) |
| Uma tabela da Gold foi apagada | o `CREATE OR REPLACE` recria | igual a "nada mudou" |
| A Silver está vazia ou não existe | a pré-condição para antes de criar o schema | execução vermelha; nada é criado nem recriado |
| Duas execuções ao mesmo tempo | impedido pelo `max_concurrent_runs: 1` do Job (à mão, não rode duas) | uma só execução por vez |

### Execuções provadas *(06/12/2026, Run all no Git folder, serverless)*

| Execução | O que aconteceu | Lido no banco pela CLI, só leitura |
|---|---|---|
| 1 (10:57, horário de Brasília) | primeira criação do schema e das tabelas; a última célula mostrou a linha `OK:` | mensal 132 linhas, 110 positivas, 0 com `tem_valor_fora_da_faixa`; anual 11 linhas, soma de `meses_juro_real_positivo` 110; tipos e 13 comentários iguais ao Contrato; histórico da mensal: versão 0 `CREATE OR REPLACE TABLE AS SELECT`, versão 1 `CHANGE COLUMNS` |
| 2 (11:01, nada mudou) | as duas tabelas recriadas | mesmas contagens; o conteúdo da mensal é igual ao da versão 0 (`EXCEPT` nos dois sentidos: 0 linhas); histórico da mensal: versões 2 `CREATE OR REPLACE TABLE AS SELECT` e 3 `CHANGE COLUMNS`; os 13 comentários continuam iguais ao Contrato |

## Como a execução termina

- **Regra:** o sucesso só aparece depois das duas tabelas e de todas as conferências, com números lidos do banco. A falha diz o que se esperava e o que se achou, e termina vermelha.
- **Sucesso:** a última célula mostra uma tabela de 1 linha e 1 coluna, `resultado`, com o texto:
```
OK: juro_real.gold.juro_real_mensal com 132 meses (01/2015 a 12/2025), 110 com juro real positivo; juro_real.gold.juro_real_anual com 11 anos (2015 a 2025); GC1 a GC6 conferidas
```
  Os números saem de `count(*)`, `count_if`, `min` e `max` das próprias tabelas, com milhar com ponto quando passar de 999.
- **O que mais aparece, declarado:**
  - a célula Markdown, formatada, no topo;
  - em cada `CREATE OR REPLACE TABLE ... AS SELECT`, uma tabela de resultado com as colunas `num_affected_rows` e `num_inserted_rows` e **0 linhas** ("No rows returned"); em cada `ALTER TABLE`, o texto `OK` (os dois medidos em 06/12/2026, em `workspace.default`);
  - as células de pré-condição e de conferência, quando passam, mostram uma tabela com a coluna `erro` (tipo VOID) e 0 linhas (medido em 06/12/2026 no SQL warehouse, com o SQL da pré-condição).
- **Critério de aceite:** a linha `OK: juro_real.gold` aparece uma vez só, na última célula, e só quando GC1 a GC6 passam. Numa execução vermelha, a última célula não roda.

## Mensagens de falha

- **Regras:** cada mensagem diz o esperado e o achado; as partes são separadas por ` | `, porque o `raise_error` leva uma linha só; nenhum valor esperado é fixo no texto.
- Os valores dos exemplos são ilustrativos.

**Pré-condição:**
```
Silver não está pronta para a Gold: juro_real.silver.ipca vazia | juro_real.silver.selic_meta vazia
```
Uma tabela que não existe aparece como o próprio erro do Spark (`TABLE_OR_VIEW_NOT_FOUND`). As tabelas vazias aparecem em ordem alfabética: `ipca`, depois `selic_meta` (P4 da implementação, 06/12/2026).

**Conferências:** todas juntas, na ordem GC1 a GC6. Cada conferência que falha vira **uma** parte, com o esperado, o achado e o primeiro caso; o N de "N falha(s)" conta conferências, e não casos (P5 da implementação, decidido em 06/12/2026). Exemplos, ilustrativos, das partes que o exemplo completo abaixo não mostra:
- `GC1 anual 10 linhas, esperado 11 (anos com dezembro na mensal)`;
- `GC1 soma da anual 131 meses x 132 meses do IPCA na Silver`, e `GC1 soma da anual 4.017 dias x 4.018 dias da Selic na Silver`;
- `GC2 mensal 03/2020: 11 meses de IPCA na janela, esperado 12`;
- `GC4 anual 2022: 4 meses positivos x 5 na mensal`;
- `GC5 mensal 03/2022: selic 12.5378 x 12.5379 recalculada da Silver`.

Exemplo completo:
```
3 falha(s) na conferência da Gold: GC1 mensal 131 linhas, esperado 132 (meses do IPCA na Silver de 01/2015 a 12/2025) | GC3 anual 2022 difere da mensal 12/2022: selic 12.5378 x 12.5379 | GC6 tem_valor_fora_da_faixa difere da Silver em 2 meses (ex.: 03/2020)
```

## Entrega

- A IA que implementa:
  - não acrescenta requisito e pergunta se algo estiver ambíguo;
  - escreve as suposições no fim desta spec;
  - nunca roda nada no workspace real;
  - entrega os comandos que o usuário roda: uma execução e uma segunda, seguida.
- Quando uma conferência não pega o erro que deveria pegar, ela para e avisa, em vez de ajustar uma à outra. O mesmo vale para o que a GD8 deixou para as execuções 1 e 2.
- **Artefatos, na ordem:**
  1. `notebooks/gold_juro_real.sql`, com a célula Markdown no topo citando GD1 a GD11. **É o único artefato da sessão de implementação** (decidido em 06/12/2026, como na Silver). Ela não faz commit: o usuário lê o diff e faz o commit;
  2. depois que as duas execuções do usuário passarem, a seção da Gold no `README.md`: as duas perguntas, o grão, as colunas, as decisões com os motivos medidos, as conferências, as contagens lidas do banco e as limitações (a Selic aproximada);
  3. depois disso, a seção da Gold no `ARQUITETURA.md`.

  Um commit por passo. **Motivo da ordem:** o README só leva números provados pela execução.
- **Como o usuário roda:** depois do Pull no Git folder, abre `notebooks/gold_juro_real` no próprio Git folder, liga o serverless e roda tudo (**Run all**). Não há parâmetro. Rodar um notebook não muda o arquivo do repositório, então não vira mudança pendente. Depois, roda tudo de novo, para a 2ª execução.

## Suposições da spec

- O IPCA de cada ano bate com o IPCA anual do IBGE (gabarito externo, não medido aqui).
- Não se observou se, entre o CTAS e o `ALTER`, os comentários da execução anterior somem por um instante (GD8); o `ALTER` roda em toda execução.

## Fica para a spec do consumo (dashboard)

- A tela lê só a Gold e não calcula: todo número sai pronto de uma das duas tabelas.
- Sugestões de leitura, a decidir lá: uma linha do tempo de `juro_real_12m_pct` com o zero marcado; barras por ano de `juro_real_ano_pct`; e o rótulo dizendo "Selic: meta acumulada, aproximação".

## Fica para a spec do Job (bundle)

- A task da Gold depende das duas Silvers (`depends_on`) e roda por último.
- Uma Gold vazia deixa o Job vermelho: a GC1 já exige pelo menos 1 linha em cada tabela, então a própria task da Gold é a tarefa final.
- `max_concurrent_runs: 1`.
- A Gold não tem parâmetro.

## Suposições da implementação (a revisar)

(vazia: S1 a S18 viraram os Detalhes da implementação I1 a I18 em 06/12/2026)
