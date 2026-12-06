-- Databricks notebook source
-- MAGIC %md
-- MAGIC Gold do juro real: **duas tabelas, uma por pergunta**, lidas só da Silver (`specs/gold.md`).
-- MAGIC
-- MAGIC Decisões:
-- MAGIC - GD1: `juro_real_mensal` (mês a mês, janela de 12 meses) e `juro_real_anual` (ano fechado e meses positivos).
-- MAGIC - GD2: a Selic do mês é a acumulada nos mesmos 12 meses do IPCA.
-- MAGIC - GD3: juro real de Fisher, calculado antes de arredondar; `juro_real_positivo` sai da coluna arredondada.
-- MAGIC - GD4: cada dia da Selic vale `(1 + taxa_aa/100) ^ (1 / dias do ano)`.
-- MAGIC - GD5: taxas em % com 4 casas, `DECIMAL(8,4)`.
-- MAGIC - GD6: a anual é a linha de dezembro da mensal mais a contagem de meses positivos.
-- MAGIC - GD7: `tem_valor_fora_da_faixa` mostra a marca da Silver, sem filtrar.
-- MAGIC - GD8: notebook só de SQL; uma view `calculo_mensal` é a definição única; `CREATE OR REPLACE TABLE ... AS SELECT` e, na célula seguinte, um `ALTER TABLE` com os comentários das colunas.
-- MAGIC - GD9: de jan/2015 ao último mês completo, sem mudar o SQL quando a Silver crescer.
-- MAGIC - GD10: nomes com a janela e a unidade (`_12m`, `_ano`, `_pct`).
-- MAGIC - GD11: conferências GC1 a GC6 num `SELECT` só, depois das duas tabelas; qualquer falha deixa a execução vermelha.

-- COMMAND ----------

-- GD8, passo 2: sem o ANSI, um CAST para DECIMAL(8,4) que estoura viraria nulo, e a GC5 passaria calada.
SET spark.sql.ansi.enabled = true

-- COMMAND ----------

-- GD8, passo 3: pré-condição, antes de criar qualquer coisa. Uma tabela que não existe dá TABLE_OR_VIEW_NOT_FOUND.
SELECT raise_error(concat_ws('', 'Silver não está pronta para a Gold: ', mensagem)) AS erro
FROM (
  SELECT nullif(concat_ws(' | ',
    CASE WHEN (SELECT count(*) FROM juro_real.silver.ipca) = 0 THEN 'juro_real.silver.ipca vazia' END,
    CASE WHEN (SELECT count(*) FROM juro_real.silver.selic_meta) = 0 THEN 'juro_real.silver.selic_meta vazia' END
  ), '') AS mensagem
)
WHERE mensagem IS NOT NULL

-- COMMAND ----------

-- GD8, passo 4
CREATE SCHEMA IF NOT EXISTS juro_real.gold

-- COMMAND ----------

-- GD8, passo 5: a definição única do cálculo (GD2 a GD5, GD7, GD9). As duas tabelas leem esta view.
CREATE OR REPLACE TEMPORARY VIEW calculo_mensal AS
WITH
-- GD9: o último mês completo é o maior mês com o IPCA de M na Silver e a Selic do último dia de M.
ultimo AS (
  SELECT max(i.mes) AS mes
  FROM juro_real.silver.ipca i
  JOIN juro_real.silver.selic_meta s ON s.data = last_day(i.mes)
),
-- GD9: jan/2015 é fixo; os meses do meio não são filtrados (a GC2 pega uma janela incompleta).
meses AS (
  SELECT i.mes
  FROM juro_real.silver.ipca i
  CROSS JOIN ultimo u
  WHERE i.mes >= DATE '2015-01-01' AND i.mes <= u.mes
),
-- GD2 e GD4: a meta composta dia a dia na janela de 12 meses; o dia vale (1 + taxa/100) ^ (1 / dias do ano).
-- LEFT JOIN: um mês sem dias na janela continua na view, com valor nulo, e a GC2 fica vermelha.
selic_janela AS (
  SELECT m.mes,
         exp(sum(ln(CAST(1 + s.taxa_aa / 100 AS DOUBLE)) / dayofyear(make_date(year(s.data), 12, 31)))) AS fator,
         coalesce(bool_or(s.fora_da_faixa_medida), false) AS fora
  FROM meses m
  LEFT JOIN juro_real.silver.selic_meta s ON s.data BETWEEN add_months(m.mes, -11) AND last_day(m.mes)
  GROUP BY m.mes
),
-- GD2: o IPCA da janela é o produto de (1 + variacao_mensal/100) dos 12 meses.
ipca_janela AS (
  SELECT m.mes,
         exp(sum(ln(CAST(1 + i.variacao_mensal / 100 AS DOUBLE)))) AS fator,
         coalesce(bool_or(i.fora_da_faixa_medida), false) AS fora
  FROM meses m
  LEFT JOIN juro_real.silver.ipca i ON i.mes BETWEEN add_months(m.mes, -11) AND m.mes
  GROUP BY m.mes
),
-- GD3 e GD5: Fisher com os fatores sem arredondar; depois, em %, 4 casas, meio para cima.
taxas AS (
  SELECT m.mes,
         CAST(round((s.fator - 1) * 100, 4) AS DECIMAL(8,4)) AS selic_12m_pct,
         CAST(round((i.fator - 1) * 100, 4) AS DECIMAL(8,4)) AS ipca_12m_pct,
         CAST(round((s.fator / i.fator - 1) * 100, 4) AS DECIMAL(8,4)) AS juro_real_12m_pct,
         s.fora OR i.fora AS tem_valor_fora_da_faixa
  FROM meses m
  JOIN selic_janela s ON s.mes = m.mes
  JOIN ipca_janela i ON i.mes = m.mes
)
-- GD3: o positivo sai da coluna já arredondada; zero conta como false.
SELECT mes, selic_12m_pct, ipca_12m_pct, juro_real_12m_pct,
       juro_real_12m_pct > 0 AS juro_real_positivo,
       tem_valor_fora_da_faixa
FROM taxas

-- COMMAND ----------

-- GD8, passo 6: os dados trocam de uma vez. O CTAS não aceita lista de colunas; os comentários entram na célula seguinte.
CREATE OR REPLACE TABLE juro_real.gold.juro_real_mensal
COMMENT 'Grão: 1 linha por mês (mes = dia 01), de jan/2015 ao último mês com 12 meses completos na Silver. Pergunta: a Selic pagou acima da inflação? Compara a meta Selic acumulada nos 12 meses que terminam no mês com o IPCA acumulado nos mesmos 12 meses, e dá o juro real pela fórmula de Fisher. Taxas em %, com 4 casas. A Selic é uma aproximação: a meta composta por dia corrido, e não a Selic efetiva. Lida de juro_real.silver.selic_meta e juro_real.silver.ipca; recriada a cada execução.'
AS
SELECT mes, selic_12m_pct, ipca_12m_pct, juro_real_12m_pct, juro_real_positivo, tem_valor_fora_da_faixa
FROM calculo_mensal
ORDER BY mes

-- COMMAND ----------

-- GD8, passo 6 (cont.): um ALTER por tabela, com todas as colunas; roda em toda execução.
ALTER TABLE juro_real.gold.juro_real_mensal ALTER COLUMN
  mes COMMENT 'Mês de referência, no dia 01. A janela de 12 meses vai de mes − 11 meses até mes, inclusive.',
  selic_12m_pct COMMENT 'Meta Selic acumulada nos 12 meses da janela, em % (14.4138 = 14,4138%). Cada dia vale (1 + taxa_aa/100) elevado a 1/dias do ano. Não é a Selic efetiva (SGS 11).',
  ipca_12m_pct COMMENT 'IPCA acumulado nos 12 meses da janela, em %: o produto de (1 + variacao_mensal/100), menos 1.',
  juro_real_12m_pct COMMENT 'Juro real nos 12 meses da janela, em %, pela fórmula de Fisher: (1 + Selic) / (1 + IPCA) − 1, calculado antes de arredondar.',
  juro_real_positivo COMMENT 'true quando juro_real_12m_pct > 0: a Selic pagou acima da inflação nos 12 meses. Zero conta como false.',
  tem_valor_fora_da_faixa COMMENT 'true quando algum dia da Selic ou mês do IPCA da janela está marcado em fora_da_faixa_medida na Silver. É uma marca para olhar: o mês não é filtrado.'

-- COMMAND ----------

-- GD8, passo 7. GD6: a linha do ano é a de dezembro da mensal; os meses positivos são os 12 meses do ano.
-- count(CASE WHEN ... THEN 1 END) sem ELSE: só conta o true.
CREATE OR REPLACE TABLE juro_real.gold.juro_real_anual
COMMENT 'Grão: 1 linha por ano civil, de 2015 ao último ano com dezembro em juro_real_mensal. Pergunta: em cada ano, a Selic pagou acima da inflação, e em quantos meses? Selic e IPCA acumulados de janeiro a dezembro (iguais à linha de dezembro de juro_real_mensal) e o juro real de Fisher, em %, com 4 casas. Lida da Silver pela mesma definição da mensal; recriada a cada execução.'
AS
SELECT ano, selic_ano_pct, ipca_ano_pct, juro_real_ano_pct, meses_juro_real_positivo
FROM (
  SELECT mes,
         CAST(year(mes) AS INT) AS ano,
         selic_12m_pct AS selic_ano_pct,
         ipca_12m_pct AS ipca_ano_pct,
         juro_real_12m_pct AS juro_real_ano_pct,
         CAST(count(CASE WHEN juro_real_positivo THEN 1 END) OVER (PARTITION BY year(mes)) AS INT) AS meses_juro_real_positivo
  FROM calculo_mensal
)
WHERE month(mes) = 12
ORDER BY ano

-- COMMAND ----------

-- GD8, passo 7 (cont.)
ALTER TABLE juro_real.gold.juro_real_anual ALTER COLUMN
  ano COMMENT 'Ano civil. A janela vai de 01/01 a 31/12.',
  selic_ano_pct COMMENT 'Meta Selic acumulada de janeiro a dezembro, em %, composta por dia corrido. Não é a Selic efetiva (SGS 11).',
  ipca_ano_pct COMMENT 'IPCA acumulado de janeiro a dezembro, em %.',
  juro_real_ano_pct COMMENT 'Juro real do ano, em %, pela fórmula de Fisher, calculado antes de arredondar.',
  meses_juro_real_positivo COMMENT 'Quantos dos 12 meses do ano têm juro_real_positivo = true em juro_real_mensal. Cada mês olha os 12 meses anteriores, então conta também a Selic e o IPCA do ano anterior. De 0 a 12.'

-- COMMAND ----------

-- GD8, passo 8 e GD11: GC1 a GC6 num SELECT só. Cada GCn devolve nulo quando passa, ou uma parte da mensagem.
-- Regras de escrita: a mensagem usa concat_ws('', ...) (concat com um nulo daria nulo e esconderia a falha), e toda
-- comparação é null-safe (<=>), porque um nulo comparado com <> não conta como diferença.
-- GC2, GC5 e GC6 recalculam da Silver por outro caminho, e não pela view calculo_mensal.
WITH
-- GC1: o último mês completo e os meses esperados, recalculados da Silver (GD9).
ultimo AS (
  SELECT max(i.mes) AS mes
  FROM juro_real.silver.ipca i
  JOIN juro_real.silver.selic_meta s ON s.data = last_day(i.mes)
),
esperado AS (
  SELECT count(*) AS n, min(i.mes) AS primeiro, max(i.mes) AS ultimo
  FROM juro_real.silver.ipca i
  CROSS JOIN ultimo u
  WHERE i.mes >= DATE '2015-01-01' AND i.mes <= u.mes
),
g1_mensal AS (SELECT count(*) AS n, count(DISTINCT mes) AS d FROM juro_real.gold.juro_real_mensal),
g1_anual AS (SELECT count(*) AS n, count(DISTINCT ano) AS d FROM juro_real.gold.juro_real_anual),
g1_dezembros AS (SELECT count(*) AS n FROM juro_real.gold.juro_real_mensal WHERE month(mes) = 12),
-- A soma contra a Silver: meses e dias cobertos pela anual (12 por ano; dias do calendário) x o que a Silver tem nesses anos.
g1_cobertos AS (
  SELECT count(*) * 12 AS meses, coalesce(sum(dayofyear(make_date(ano, 12, 31))), 0) AS dias
  FROM juro_real.gold.juro_real_anual
),
g1_silver AS (
  SELECT
    (SELECT count(*) FROM juro_real.silver.ipca i
       LEFT SEMI JOIN juro_real.gold.juro_real_anual a ON a.ano = year(i.mes)) AS meses,
    (SELECT count(*) FROM juro_real.silver.selic_meta s
       LEFT SEMI JOIN juro_real.gold.juro_real_anual a ON a.ano = year(s.data)) AS dias
),
gc1 AS (
  SELECT nullif(concat_ws(' | ',
    CASE WHEN m.n = 0 OR m.n <> e.n OR m.d <> m.n THEN
      concat_ws('', 'GC1 mensal ', CAST(m.n AS STRING), ' linhas',
        CASE WHEN m.d <> m.n THEN concat_ws('', ' (', CAST(m.d AS STRING), ' meses distintos)') ELSE '' END,
        ', esperado ', CAST(e.n AS STRING), ' (meses do IPCA na Silver de ',
        coalesce(date_format(e.primeiro, 'MM/yyyy'), '?'), ' a ', coalesce(date_format(e.ultimo, 'MM/yyyy'), '?'), ')')
    END,
    CASE WHEN a.n = 0 OR a.n <> z.n OR a.d <> a.n THEN
      concat_ws('', 'GC1 anual ', CAST(a.n AS STRING), ' linhas',
        CASE WHEN a.d <> a.n THEN concat_ws('', ' (', CAST(a.d AS STRING), ' anos distintos)') ELSE '' END,
        ', esperado ', CAST(z.n AS STRING), ' (anos com dezembro na mensal)')
    END,
    CASE WHEN NOT (c.meses <=> s.meses) THEN
      concat_ws('', 'GC1 soma da anual ', CAST(c.meses AS STRING), ' meses x ', CAST(s.meses AS STRING),
        ' meses do IPCA na Silver')
    END,
    CASE WHEN NOT (c.dias <=> s.dias) THEN
      concat_ws('', 'GC1 soma da anual ', translate(format_number(c.dias, 0), ',', '.'), ' dias x ',
        translate(format_number(s.dias, 0), ',', '.'), ' dias da Selic na Silver')
    END
  ), '') AS m
  FROM g1_mensal m
  CROSS JOIN esperado e
  CROSS JOIN g1_anual a
  CROSS JOIN g1_dezembros z
  CROSS JOIN g1_cobertos c
  CROSS JOIN g1_silver s
),
-- GC2: para cada mês da mensal, os meses de IPCA e os dias da Selic da janela, contados na Silver.
g2_ipca AS (
  SELECT m.mes, count(i.mes) AS n
  FROM juro_real.gold.juro_real_mensal m
  LEFT JOIN juro_real.silver.ipca i ON i.mes BETWEEN add_months(m.mes, -11) AND m.mes
  GROUP BY m.mes
),
g2_dias AS (
  SELECT m.mes, count(s.data) AS n
  FROM juro_real.gold.juro_real_mensal m
  LEFT JOIN juro_real.silver.selic_meta s ON s.data BETWEEN add_months(m.mes, -11) AND last_day(m.mes)
  GROUP BY m.mes
),
g2 AS (
  SELECT a.mes, a.n AS n_ipca, b.n AS n_dias,
         datediff(last_day(a.mes), add_months(a.mes, -11)) + 1 AS calendario
  FROM g2_ipca a
  JOIN g2_dias b ON b.mes = a.mes
),
gc2 AS (
  SELECT CASE WHEN count(*) FILTER (WHERE n_ipca <> 12 OR n_dias <> calendario) > 0 THEN
    min_by(
      concat_ws('', 'GC2 mensal ', date_format(mes, 'MM/yyyy'), ': ',
        concat_ws(', ',
          CASE WHEN n_ipca <> 12 THEN concat_ws('', CAST(n_ipca AS STRING), ' meses de IPCA na janela, esperado 12') END,
          CASE WHEN n_dias <> calendario THEN
            concat_ws('', CAST(n_dias AS STRING), ' dias da Selic na janela, esperado ', CAST(calendario AS STRING))
          END)),
      mes) FILTER (WHERE n_ipca <> 12 OR n_dias <> calendario)
  END AS m
  FROM g2
),
-- GC3: cada linha da anual = a linha de dezembro do mesmo ano na mensal, nas três taxas, exato.
g3 AS (
  SELECT a.ano,
         NOT (a.selic_ano_pct <=> d.selic_12m_pct
              AND a.ipca_ano_pct <=> d.ipca_12m_pct
              AND a.juro_real_ano_pct <=> d.juro_real_12m_pct) AS falha,
         concat_ws('', 'GC3 anual ', CAST(a.ano AS STRING), ' difere da mensal 12/', CAST(a.ano AS STRING), ': ',
           concat_ws(', ',
             CASE WHEN NOT (a.selic_ano_pct <=> d.selic_12m_pct) THEN
               concat_ws('', 'selic ', coalesce(CAST(a.selic_ano_pct AS STRING), 'ausente'), ' x ',
                 coalesce(CAST(d.selic_12m_pct AS STRING), 'ausente')) END,
             CASE WHEN NOT (a.ipca_ano_pct <=> d.ipca_12m_pct) THEN
               concat_ws('', 'ipca ', coalesce(CAST(a.ipca_ano_pct AS STRING), 'ausente'), ' x ',
                 coalesce(CAST(d.ipca_12m_pct AS STRING), 'ausente')) END,
             CASE WHEN NOT (a.juro_real_ano_pct <=> d.juro_real_12m_pct) THEN
               concat_ws('', 'juro_real ', coalesce(CAST(a.juro_real_ano_pct AS STRING), 'ausente'), ' x ',
                 coalesce(CAST(d.juro_real_12m_pct AS STRING), 'ausente')) END)) AS msg
  FROM juro_real.gold.juro_real_anual a
  LEFT JOIN juro_real.gold.juro_real_mensal d ON d.mes = make_date(a.ano, 12, 1)
),
gc3 AS (
  SELECT CASE WHEN count(*) FILTER (WHERE falha) > 0 THEN min_by(msg, ano) FILTER (WHERE falha) END AS m
  FROM g3
),
-- GC4: em cada ano da anual, os meses positivos = a contagem de juro_real_positivo da mensal naquele ano (dois erros
-- que se compensam no total passariam por uma soma); e cada ano de 0 a 12.
g4 AS (
  SELECT a.ano, a.meses_juro_real_positivo AS na_anual,
         count(CASE WHEN me.juro_real_positivo THEN 1 END) AS na_mensal
  FROM juro_real.gold.juro_real_anual a
  LEFT JOIN juro_real.gold.juro_real_mensal me ON year(me.mes) = a.ano
  GROUP BY a.ano, a.meses_juro_real_positivo
),
gc4 AS (
  SELECT nullif(concat_ws(' | ',
    min_by(
      concat_ws('', 'GC4 anual ', CAST(ano AS STRING), ': ', coalesce(CAST(na_anual AS STRING), 'nulo'),
        ' meses positivos x ', CAST(na_mensal AS STRING), ' na mensal'),
      ano) FILTER (WHERE NOT (na_anual <=> na_mensal)),
    min_by(
      concat_ws('', 'GC4 ano ', CAST(ano AS STRING), ' com ', coalesce(CAST(na_anual AS STRING), 'nulo'),
        ' meses (esperado de 0 a 12)'),
      ano) FILTER (WHERE NOT coalesce(na_anual BETWEEN 0 AND 12, false))
  ), '') AS m
  FROM g4
),
-- GC5: para cada mês, a Selic e o IPCA recalculados direto na Silver, uma subconsulta por mês, sem a view e sem
-- função de janela (GD11); Fisher com eles, arredondado como na GD5; e o positivo desse juro arredondado.
g5_janela AS (
  SELECT m.*, add_months(m.mes, -11) AS ini, last_day(m.mes) AS fim
  FROM juro_real.gold.juro_real_mensal m
),
g5_fatores AS (
  SELECT j.mes, j.selic_12m_pct, j.ipca_12m_pct, j.juro_real_12m_pct, j.juro_real_positivo,
         (SELECT exp(sum(ln(CAST(1 + s.taxa_aa / 100 AS DOUBLE)) / dayofyear(make_date(year(s.data), 12, 31))))
            FROM juro_real.silver.selic_meta s
           WHERE s.data BETWEEN j.ini AND j.fim) AS fs,
         (SELECT exp(sum(ln(CAST(1 + i.variacao_mensal / 100 AS DOUBLE))))
            FROM juro_real.silver.ipca i
           WHERE i.mes BETWEEN j.ini AND j.mes) AS fi
  FROM g5_janela j
),
g5_taxas AS (
  SELECT mes, selic_12m_pct, ipca_12m_pct, juro_real_12m_pct, juro_real_positivo,
         CAST(round((fs - 1) * 100, 4) AS DECIMAL(8,4)) AS r_selic,
         CAST(round((fi - 1) * 100, 4) AS DECIMAL(8,4)) AS r_ipca,
         CAST(round((fs / fi - 1) * 100, 4) AS DECIMAL(8,4)) AS r_juro
  FROM g5_fatores
),
g5 AS (
  SELECT *, r_juro > 0 AS r_positivo,
         NOT (selic_12m_pct <=> r_selic AND ipca_12m_pct <=> r_ipca AND juro_real_12m_pct <=> r_juro
              AND juro_real_positivo <=> (r_juro > 0)) AS falha
  FROM g5_taxas
),
gc5 AS (
  SELECT CASE WHEN count(*) FILTER (WHERE falha) > 0 THEN
    min_by(
      concat_ws('', 'GC5 mensal ', date_format(mes, 'MM/yyyy'), ': ',
        concat_ws(', ',
          CASE WHEN NOT (selic_12m_pct <=> r_selic) THEN
            concat_ws('', 'selic ', CAST(selic_12m_pct AS STRING), ' x ', coalesce(CAST(r_selic AS STRING), 'nula')) END,
          CASE WHEN NOT (ipca_12m_pct <=> r_ipca) THEN
            concat_ws('', 'ipca ', CAST(ipca_12m_pct AS STRING), ' x ', coalesce(CAST(r_ipca AS STRING), 'nula')) END,
          CASE WHEN NOT (juro_real_12m_pct <=> r_juro) THEN
            concat_ws('', 'juro_real ', CAST(juro_real_12m_pct AS STRING), ' x ', coalesce(CAST(r_juro AS STRING), 'nula')) END,
          CASE WHEN NOT (juro_real_positivo <=> r_positivo) THEN
            concat_ws('', 'juro_real_positivo ', CAST(juro_real_positivo AS STRING), ' x ',
              coalesce(CAST(r_positivo AS STRING), 'nula')) END),
        ' recalculada da Silver'),
      mes) FILTER (WHERE falha)
  END AS m
  FROM g5
),
-- GC6: a marca recalculada da Silver (algum dia da Selic ou mês do IPCA da janela com fora_da_faixa_medida) = a da mensal.
g6_selic AS (
  SELECT m.mes, m.tem_valor_fora_da_faixa AS marca, count(s.data) FILTER (WHERE s.fora_da_faixa_medida) AS n
  FROM juro_real.gold.juro_real_mensal m
  LEFT JOIN juro_real.silver.selic_meta s ON s.data BETWEEN add_months(m.mes, -11) AND last_day(m.mes)
  GROUP BY m.mes, m.tem_valor_fora_da_faixa
),
g6_ipca AS (
  SELECT m.mes, count(i.mes) FILTER (WHERE i.fora_da_faixa_medida) AS n
  FROM juro_real.gold.juro_real_mensal m
  LEFT JOIN juro_real.silver.ipca i ON i.mes BETWEEN add_months(m.mes, -11) AND m.mes
  GROUP BY m.mes
),
g6 AS (
  SELECT s.mes, NOT (s.marca <=> (s.n > 0 OR i.n > 0)) AS falha
  FROM g6_selic s
  JOIN g6_ipca i ON i.mes = s.mes
),
gc6 AS (
  SELECT CASE WHEN count(*) FILTER (WHERE falha) > 0 THEN
    concat_ws('', 'GC6 tem_valor_fora_da_faixa difere da Silver em ', CAST(count(*) FILTER (WHERE falha) AS STRING),
      ' meses (ex.: ', date_format(min(mes) FILTER (WHERE falha), 'MM/yyyy'), ')')
  END AS m
  FROM g6
)
SELECT raise_error(concat_ws('', CAST(n AS STRING), ' falha(s) na conferência da Gold: ', mensagem)) AS erro
FROM (
  SELECT concat_ws(' | ', gc1.m, gc2.m, gc3.m, gc4.m, gc5.m, gc6.m) AS mensagem,
         CAST(gc1.m IS NOT NULL AS INT) + CAST(gc2.m IS NOT NULL AS INT) + CAST(gc3.m IS NOT NULL AS INT)
           + CAST(gc4.m IS NOT NULL AS INT) + CAST(gc5.m IS NOT NULL AS INT) + CAST(gc6.m IS NOT NULL AS INT) AS n
  FROM gc1
  CROSS JOIN gc2
  CROSS JOIN gc3
  CROSS JOIN gc4
  CROSS JOIN gc5
  CROSS JOIN gc6
)
WHERE mensagem <> ''

-- COMMAND ----------

-- GD8, passo 9: só chega aqui se GC1 a GC6 passaram. Os números saem das próprias tabelas, com milhar com ponto.
SELECT concat_ws('',
  'OK: juro_real.gold.juro_real_mensal com ', translate(format_number(m.linhas, 0), ',', '.'), ' meses (',
  date_format(m.primeiro, 'MM/yyyy'), ' a ', date_format(m.ultimo, 'MM/yyyy'), '), ',
  translate(format_number(m.positivos, 0), ',', '.'), ' com juro real positivo; ',
  'juro_real.gold.juro_real_anual com ', translate(format_number(a.linhas, 0), ',', '.'), ' anos (',
  CAST(a.primeiro AS STRING), ' a ', CAST(a.ultimo AS STRING), '); GC1 a GC6 conferidas') AS resultado
FROM (
  SELECT count(*) AS linhas, count_if(juro_real_positivo) AS positivos, min(mes) AS primeiro, max(mes) AS ultimo
  FROM juro_real.gold.juro_real_mensal
) m
CROSS JOIN (
  SELECT count(*) AS linhas, min(ano) AS primeiro, max(ano) AS ultimo
  FROM juro_real.gold.juro_real_anual
) a
