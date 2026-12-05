# Databricks notebook source
# MAGIC %md
# MAGIC Refino (Bronze -> Silver) de **uma** série por execução, em `juro_real.silver.<serie>`.
# MAGIC
# MAGIC Decisões de `specs/silver.md`:
# MAGIC - SV1: uma tabela por série, um notebook; o que muda entre as séries mora em `SERIES`, sem desvio por série.
# MAGIC - SV2: widget validado, sessão configurada (ANSI e UTC), pré-condição da Bronze; **verifica tudo e só depois cria**.
# MAGIC - SV3: `to_date` com formato declarado e `CAST` para DECIMAL(5,2); guardas G1 (ida e volta) e G2 (nulos).
# MAGIC - SV4: `CREATE TABLE` com contrato (NOT NULL, chave primária com nome, Change Data Feed, comentários).
# MAGIC - SV5: todas as linhas da Bronze; nada é apagado nem preenchido.
# MAGIC - SV6: R1 a R3 falham a execução; R4 marca (`fora_da_faixa_medida`) e avisa.
# MAGIC - SV7: origem com `row_number`; `MERGE` com condição de versão e de valor; o esperado é calculado antes.
# MAGIC - SV8: conferências V1 a V5 depois do `MERGE`; qualquer falha deixa a execução vermelha.
# MAGIC
# MAGIC Célula Markdown, e não docstring: em notebook, um texto solto é impresso como saída.

# COMMAND ----------

# Nomes (spec: Nomes). CATALOGO é declarado uma vez; o resto é montado a partir dele e da série.
CATALOGO = "juro_real"

COMENTARIO_INGERIDO_EM = (
    "Quando este valor chegou: o `_ingested_at` da carga da Bronze em que ele apareceu pela primeira vez, em UTC. "
    "Uma carga nova da Bronze com o mesmo valor não o muda; só muda quando o valor muda. "
    "Não é a data de publicação pelo Banco Central."
)

# O que muda entre as séries (SV1). Os textos são os da seção "Contrato" da spec.
SERIES = {
    "selic_meta": {
        "chave": "data",
        "valor": "taxa_aa",
        "faixa_min": "2.00",
        "faixa_max": "15.00",
        "chave_dia_01": False,
        "comentario_tabela": (
            "Meta Selic definida pelo Copom (SGS 432 do Banco Central), uma linha por dia corrido, inclusive fins de "
            "semana e feriados (a série repete a meta vigente). Chave: data. Escopo: todas as linhas da Bronze "
            "selic_meta_raw; o período é o que a Bronze carregou (consulte min e max de data). Taxa em % ao ano, "
            "como publicada. Não é a Selic efetiva (SGS 11). Para um valor por mês, a Gold decide como agregar. "
            "Atualizada por MERGE; o Change Data Feed guarda cada mudança."
        ),
        "comentarios": {
            "data": (
                "Dia a que a meta se aplica. Vem de `data` da Bronze (texto dd/MM/aaaa), convertida com o formato "
                "declarado. Chave da tabela."
            ),
            "taxa_aa": (
                "Meta Selic em % ao ano (15.00 = 15% a.a.), com 2 casas como na fonte. Vem de `valor` da Bronze, "
                "sem arredondamento (a execução confere a ida e volta para texto)."
            ),
            "ingerido_em": COMENTARIO_INGERIDO_EM,
            "fora_da_faixa_medida": (
                "true quando `taxa_aa` está fora da faixa vista em 2014–2025 (2,00 a 15,00, medida em 05/12/2026). "
                "É uma marca para alguém olhar, e não um erro: a Gold não filtra."
            ),
        },
    },
    "ipca": {
        "chave": "mes",
        "valor": "variacao_mensal",
        "faixa_min": "-0.68",
        "faixa_max": "1.62",
        "chave_dia_01": True,
        "comentario_tabela": (
            "IPCA, variação % mensal (SGS 433 do Banco Central; o dado original é do IBGE), uma linha por mês. "
            "Chave: mes. Escopo: todas as linhas da Bronze ipca_raw; o período é o que a Bronze carregou (consulte "
            "min e max de mes). Não é o IPCA acumulado: o acumulado em 12 meses é composto (produto de "
            "1 + variação/100), e é calculado na Gold. Atualizada por MERGE; o Change Data Feed guarda cada mudança."
        ),
        "comentarios": {
            "mes": (
                "Mês de referência, como o dia 01 do mês. A fonte publica sempre com dia 01, e a regra R3 garante. "
                "Vem de `data` da Bronze (texto dd/MM/aaaa). Chave da tabela."
            ),
            "variacao_mensal": (
                "Variação do IPCA no mês, em % (0.56 = 0,56%), com 2 casas como na fonte. Pode ser negativa "
                "(deflação: 12 meses em 2014–2025). Vem de `valor` da Bronze, sem arredondamento."
            ),
            "ingerido_em": COMENTARIO_INGERIDO_EM,
            "fora_da_faixa_medida": (
                "true quando `variacao_mensal` está fora da faixa vista em 2014–2025 (−0,68 a 1,62, medida em "
                "05/12/2026). É uma marca para alguém olhar, e não um erro: a Gold não filtra."
            ),
        },
    },
}

COLUNAS_BRONZE_OBRIGATORIAS = ["data", "valor", "_ingested_at", "_source_file"]
MAX_EXEMPLOS = 5

# COMMAND ----------

# SV2, passo 1: widget validado antes de criar qualquer coisa.
dbutils.widgets.dropdown("serie", next(iter(SERIES)), list(SERIES), "serie")
serie = dbutils.widgets.get("serie")

if serie not in SERIES:
    raise Exception(
        "parâmetros inválidos (1):\n" f"  serie inválida: {serie!r} (esperado: {' ou '.join(SERIES)})"
    )

# COMMAND ----------

# SV2, passo 2: configuração da sessão, explícita (não depende do padrão do ambiente).
spark.conf.set("spark.sql.ansi.enabled", "true")  # sem o ANSI, um texto inválido viraria nulo em vez de erro
spark.conf.set("spark.sql.session.timeZone", "UTC")

CFG = SERIES[serie]
CHAVE = CFG["chave"]
VALOR = CFG["valor"]
BRONZE = f"{CATALOGO}.bronze.{serie}_raw"
SILVER = f"{CATALOGO}.silver.{serie}"
PK = f"{serie}_pk"
FAIXA_TXT = f"{CFG['faixa_min']} a {CFG['faixa_max']}".replace(".", ",")


def fora_da_faixa(coluna):
    """Marca da R4, com os limites de SERIES como literais decimais."""
    return f"({coluna} < {CFG['faixa_min']} OR {coluna} > {CFG['faixa_max']})"


# Contrato: (nome, tipo, comentário), na ordem das colunas.
CONTRATO = [
    (CHAVE, "DATE", CFG["comentarios"][CHAVE]),
    (VALOR, "DECIMAL(5,2)", CFG["comentarios"][VALOR]),
    ("ingerido_em", "TIMESTAMP", CFG["comentarios"]["ingerido_em"]),
    ("fora_da_faixa_medida", "BOOLEAN", CFG["comentarios"]["fora_da_faixa_medida"]),
]


def mil(n):
    """Milhar com ponto."""
    return f"{n:,}".replace(",", ".")


def lit(texto):
    """Literal de texto para SQL."""
    # No Databricks a aspa dobrada ('') não escapa (a aspa some); escapa-se com barra invertida.
    return "'" + texto.replace("\\", "\\\\").replace("'", "\\'") + "'"


def um(sql):
    """Primeiro valor da primeira linha."""
    return spark.sql(sql).first()[0]


def corta(texto, n=25):
    return texto if len(texto) <= n else texto[:n] + " ..."


print(f"serie={serie}")

# COMMAND ----------

# SV2, passo 3: pré-condição da Bronze e a versão anotada (SV7). Nada é criado.
print("\n[pré-condição]")
problemas = []
versao_bronze = None
if not spark.catalog.tableExists(BRONZE):
    problemas.append("tabela não existe")
else:
    versao_bronze = spark.sql(f"DESCRIBE HISTORY {BRONZE}").agg({"version": "max"}).first()[0]
    BRONZE_V = f"{BRONZE} VERSION AS OF {versao_bronze}"  # a mesma versão do começo ao fim
    if um(f"SELECT count(*) FROM {BRONZE_V}") == 0:
        problemas.append("tabela vazia")
    colunas_bronze = spark.sql(f"SELECT * FROM {BRONZE_V} LIMIT 0").columns
    faltam = [c for c in COLUNAS_BRONZE_OBRIGATORIAS if c not in colunas_bronze]
    if faltam:
        problemas.append(f"faltam colunas: {', '.join(faltam)}")
if problemas:
    raise Exception(
        f"Bronze não está pronta para a Silver ({BRONZE}):\n" + "\n".join(f"  {p}" for p in problemas)
    )
linhas_bronze = um(f"SELECT count(*) FROM {BRONZE_V}")
print(f"OK: {BRONZE} versão {versao_bronze}, {mil(linhas_bronze)} linhas")

# COMMAND ----------

# SV3, passo 4: conversão e guardas G1 e G2. As agregações forçam a conversão em todas as linhas;
# um erro do ANSI sobe como o próprio erro do Spark. Nada é criado.
print("\n[conversão]")
spark.sql(
    f"""
    SELECT to_date(data, 'dd/MM/yyyy') AS k,
           CAST(valor AS DECIMAL(5,2)) AS v,
           data AS txt_data,
           valor AS txt_valor,
           _ingested_at,
           _source_file
    FROM {BRONZE_V}
    """
).createOrReplaceTempView("convertida")

g = spark.sql(
    """
    SELECT count(*) AS n,
           count(CASE WHEN v IS NOT NULL AND CAST(v AS STRING) <> txt_valor THEN 1 END) AS g1,
           count(CASE WHEN k IS NULL THEN 1 END) AS g2_chave,
           count(CASE WHEN v IS NULL THEN 1 END) AS g2_valor
    FROM convertida
    """
).first()

falhas_conversao = []
if g["g1"]:
    ex = spark.sql(
        f"""
        SELECT coalesce(date_format(k, 'dd/MM/yyyy'), txt_data) AS d, txt_valor, CAST(v AS STRING) AS v
        FROM convertida WHERE v IS NOT NULL AND CAST(v AS STRING) <> txt_valor
        ORDER BY txt_data, txt_valor LIMIT {MAX_EXEMPLOS}
        """
    ).collect()
    exemplos = "; ".join(f"{r['d']} '{r['txt_valor']}' -> {r['v']}" for r in ex)
    falhas_conversao.append(
        f"G1 ida e volta: {mil(g['g1'])} valores mudam ao virar DECIMAL(5,2) (esperado 0); ex.: {exemplos}"
    )
if g["g2_chave"] or g["g2_valor"]:
    ex = spark.sql(
        f"""
        SELECT DISTINCT _source_file FROM convertida WHERE k IS NULL OR v IS NULL
        ORDER BY _source_file LIMIT {MAX_EXEMPLOS}
        """
    ).collect()
    exemplos = "; ".join(f"linha de _source_file {r['_source_file']}" for r in ex)
    falhas_conversao.append(
        f"G2 nulos depois da conversão: {mil(g['g2_chave'])} em data, {mil(g['g2_valor'])} em valor "
        f"(esperado 0 e 0); ex.: {exemplos}"
    )
if falhas_conversao:
    raise Exception("\n".join(falhas_conversao))
print(f"OK: {mil(g['n'])} linhas convertidas; ida e volta do valor: 0 diferenças; nulos: 0")

# COMMAND ----------

# SV6, passo 5: regras R1 a R3 (falham a execução). Nada é criado.
print("\n[regras]")
dd = "date_format(k, 'dd/MM/yyyy')"

r1_nulas = um("SELECT count(*) FROM convertida WHERE k IS NULL")
r1_repetidas = um("SELECT count(k) - count(DISTINCT k) FROM convertida")  # linhas a mais
r1_ex = spark.sql(
    f"""
    SELECT {dd} AS d, count(*) AS n FROM convertida WHERE k IS NOT NULL
    GROUP BY k HAVING count(*) > 1 ORDER BY k LIMIT {MAX_EXEMPLOS}
    """
).collect()
r2_n = um("SELECT count(*) FROM convertida WHERE k > current_date()")
r2_hoje = um("SELECT date_format(current_date(), 'dd/MM/yyyy')")
r2_ex = spark.sql(
    f"SELECT {dd} AS d FROM convertida WHERE k > current_date() ORDER BY k LIMIT {MAX_EXEMPLOS}"
).collect()
if CFG["chave_dia_01"]:
    r3_n = um("SELECT count(*) FROM convertida WHERE dayofmonth(k) <> 1")
    r3_ex = spark.sql(
        f"SELECT {dd} AS d FROM convertida WHERE dayofmonth(k) <> 1 ORDER BY k LIMIT {MAX_EXEMPLOS}"
    ).collect()
else:
    r3_n, r3_ex = None, []

print(f"R1 chave nula ou repetida: {mil(r1_nulas + r1_repetidas)}")
print(f"R2 chave no futuro: {mil(r2_n)}")
print(f"R3 chave fora do dia 01: {'não se aplica' if r3_n is None else mil(r3_n)}")

violacoes = []
if r1_nulas or r1_repetidas:
    ex = "; ".join(f"{r['d']} ({r['n']} vezes)" for r in r1_ex)
    violacoes.append(
        f"R1 chave nula ou repetida: {mil(r1_nulas)} nulas, {mil(r1_repetidas)} repetidas (esperado 0)"
        + (f"; ex.: {ex}" if ex else "")
    )
if r2_n:
    ex = ", ".join(r["d"] for r in r2_ex)
    violacoes.append(f"R2 chave no futuro (hoje {r2_hoje}, UTC): {mil(r2_n)} (esperado 0); ex.: {ex}")
if r3_n:
    ex = ", ".join(r["d"] for r in r3_ex)
    violacoes.append(f"R3 chave fora do dia 01: {mil(r3_n)} (esperado 0); ex.: {ex}")
if violacoes:
    raise Exception(
        f"{len(violacoes)} regra(s) violada(s) na Silver ({SILVER}):\n" + "\n".join(f"  {v}" for v in violacoes)
    )
print("OK: R1 a R3 sem violação")

# COMMAND ----------

# SV7, passo 6: origem, uma linha por chave. O desempate é fixo (SV7).
origem = spark.sql(
    f"""
    SELECT k AS {CHAVE},
           v AS {VALOR},
           _ingested_at AS ingerido_em,
           {fora_da_faixa('v')} AS fora_da_faixa_medida
    FROM (
        SELECT k, v, _ingested_at,
               row_number() OVER (
                   PARTITION BY k ORDER BY _ingested_at DESC, _source_file DESC, txt_valor DESC
               ) AS rn
        FROM convertida
    )
    WHERE rn = 1
    """
)
origem.createOrReplaceTempView("origem")

# COMMAND ----------

# SV2 e SV4, passo 7: estrutura. Só chega aqui depois de todas as verificações sobre a Bronze.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOGO}.silver")

_colunas_ddl = ",\n    ".join(f"{n} {t} NOT NULL COMMENT {lit(c)}" for n, t, c in CONTRATO)
_criada = spark.sql(  # guardado numa variável: a última expressão da célula não imprime um DataFrame vazio
    f"""
    CREATE TABLE IF NOT EXISTS {SILVER} (
    {_colunas_ddl},
    CONSTRAINT {PK} PRIMARY KEY ({CHAVE})
    )
    COMMENT {lit(CFG['comentario_tabela'])}
    TBLPROPERTIES (delta.enableChangeDataFeed = true)
    """
)

# COMMAND ----------

# SV4, passo 8: a origem confere com o contrato, lido do catálogo (full_data_type, na ordem das colunas).
_tabela = [
    (r["column_name"], r["full_data_type"].lower())
    for r in spark.sql(
        f"""
        SELECT column_name, full_data_type FROM {CATALOGO}.information_schema.columns
        WHERE table_schema = 'silver' AND table_name = '{serie}' ORDER BY ordinal_position
        """
    ).collect()
]
_origem = [(n, t.lower()) for n, t in origem.dtypes]
if _tabela != _origem:
    fmt = lambda lista: ", ".join(f"{n} {t.upper()}" for n, t in lista)
    raise Exception(
        f"a origem não confere com {SILVER}:\n  na tabela: {fmt(_tabela)}\n  na origem: {fmt(_origem)}"
    )

# COMMAND ----------

# SV7, passo 9: o esperado do MERGE, calculado antes, e o MERGE.
print("\n[merge]")
esperado_ins = um(
    f"SELECT count(*) FROM origem o WHERE NOT EXISTS (SELECT 1 FROM {SILVER} a WHERE a.{CHAVE} = o.{CHAVE})"
)
esperado_upd = um(
    f"""
    SELECT count(*) FROM origem o JOIN {SILVER} a ON a.{CHAVE} = o.{CHAVE}
    WHERE o.ingerido_em > a.ingerido_em AND o.{VALOR} <> a.{VALOR}
    """
)
print(f"esperado: {mil(esperado_ins)} inseridas, {mil(esperado_upd)} atualizadas")

# Um MERGE por vez nesta tabela. A condição do valor é a exceção declarada da SV7.
r = spark.sql(
    f"""
    MERGE INTO {SILVER} AS alvo
    USING origem
    ON alvo.{CHAVE} = origem.{CHAVE}
    WHEN MATCHED AND origem.ingerido_em > alvo.ingerido_em
                 AND origem.{VALOR} <> alvo.{VALOR}
      THEN UPDATE SET *
    WHEN NOT MATCHED THEN INSERT *
    """
).collect()[0]
feito_ins, feito_upd = r["num_inserted_rows"], r["num_updated_rows"]
print(f"MERGE:    {mil(feito_ins)} inseridas, {mil(feito_upd)} atualizadas")

# COMMAND ----------

# SV8, passo 10: conferências V1 a V5, depois da escrita. Todas rodam; as falhas aparecem juntas.
print("\n[conferências]")
falhas = []

# V1: contagens iguais, recalculadas da Bronze (versão anotada).
v1_bronze = um("SELECT count(*) FROM convertida")
v1_origem = origem.count()
v1_silver = um(f"SELECT count(*) FROM {SILVER}")
v1_chaves = um(f"SELECT count(DISTINCT {CHAVE}) FROM {SILVER}")
if not (v1_bronze == v1_origem == v1_silver == v1_chaves):
    falhas.append(
        f"V1 Bronze {mil(v1_bronze)}, origem {mil(v1_origem)}, Silver {mil(v1_silver)}, "
        f"chaves distintas {mil(v1_chaves)} (esperado tudo igual)"
    )

# V2: multiconjunto (chave, valor, marca) nos dois sentidos.
bronze_marcada = (
    f"SELECT k AS c, v AS x, {fora_da_faixa('v')} AS m FROM convertida"
)
silver_marcada = f"SELECT {CHAVE} AS c, {VALOR} AS x, fora_da_faixa_medida AS m FROM {SILVER}"


def diferenca(a, b):
    """Linhas de a que não estão em b (multiconjunto): contagem e até 5 exemplos."""
    sql = f"{a} EXCEPT ALL {b}"
    n = um(f"SELECT count(*) FROM ({sql})")
    ex = spark.sql(
        f"SELECT date_format(c, 'dd/MM/yyyy') AS d, CAST(x AS STRING) AS x, CAST(m AS STRING) AS m "
        f"FROM ({sql}) ORDER BY c LIMIT {MAX_EXEMPLOS}"
    ).collect()
    return n, "; ".join(f"{e['d']} {e['x']} {e['m']}" for e in ex)


so_silver, ex_silver = diferenca(silver_marcada, bronze_marcada)
so_bronze, ex_bronze = diferenca(bronze_marcada, silver_marcada)
if so_silver or so_bronze:
    falhas.append(
        f"V2 na Silver e não na Bronze: {mil(so_silver)} (esperado 0)" + (f", ex.: {ex_silver}" if ex_silver else "")
        + f"; na Bronze e não na Silver: {mil(so_bronze)} (esperado 0)" + (f", ex.: {ex_bronze}" if ex_bronze else "")
    )

# V3: o MERGE fez o que o esperado dizia.
if (feito_ins, feito_upd) != (esperado_ins, esperado_upd):
    falhas.append(
        f"V3 MERGE inseriu {mil(feito_ins)} e atualizou {mil(feito_upd)}; "
        f"esperado {mil(esperado_ins)} e {mil(esperado_upd)}"
    )

# V4: o catálogo confere com o Contrato (colunas, tipos, NOT NULL, chave primária, comentários).
cat_colunas = spark.sql(
    f"""
    SELECT column_name, full_data_type, is_nullable, comment FROM {CATALOGO}.information_schema.columns
    WHERE table_schema = 'silver' AND table_name = '{serie}' ORDER BY ordinal_position
    """
).collect()
partes = []
nomes_esperados = [n for n, _, _ in CONTRATO]
nomes_achados = [c["column_name"] for c in cat_colunas]
if nomes_esperados != nomes_achados:
    partes.append(
        f"colunas diferentes do Contrato: esperado {', '.join(nomes_esperados)}; achado {', '.join(nomes_achados)}"
    )
achadas = {c["column_name"]: c for c in cat_colunas}
tipos = [
    f"{n} (esperado {t.lower()}, achado {achadas[n]['full_data_type']})"
    for n, t, _ in CONTRATO
    if n in achadas and achadas[n]["full_data_type"].lower() != t.lower()
]
if tipos:
    partes.append("tipos: " + ", ".join(tipos))
nulos = [f"{n} (esperado NO, achado {achadas[n]['is_nullable']})" for n, _, _ in CONTRATO if n in achadas and achadas[n]["is_nullable"] != "NO"]
if nulos:
    partes.append("NOT NULL: " + ", ".join(nulos))
comentarios = []
for n, _, esperado in CONTRATO:
    if n in achadas and achadas[n]["comment"] != esperado:
        achado = achadas[n]["comment"]
        achado_txt = "vazio" if not achado else f"'{corta(achado)}'"
        comentarios.append(f"{n} (esperado '{corta(esperado)}', achado {achado_txt})")
if comentarios:
    partes.append("comentário diferente do Contrato: " + ", ".join(comentarios))
comentario_tabela = um(
    f"SELECT first(comment) FROM {CATALOGO}.information_schema.tables "
    f"WHERE table_schema = 'silver' AND table_name = '{serie}'"
)
if comentario_tabela != CFG["comentario_tabela"]:
    partes.append("comentário da tabela: diferente do Contrato")
pks = [
    r["constraint_name"]
    for r in spark.sql(
        f"""
        SELECT constraint_name FROM {CATALOGO}.information_schema.table_constraints
        WHERE table_schema = 'silver' AND table_name = '{serie}' AND constraint_type = 'PRIMARY KEY'
        """
    ).collect()
]
if PK not in pks:
    partes.append(f"chave primária {PK}: não declarada" + (f" (achada: {', '.join(pks)})" if pks else ""))
else:
    colunas_pk = [
        r["column_name"]
        for r in spark.sql(
            f"""
            SELECT column_name FROM {CATALOGO}.information_schema.key_column_usage
            WHERE table_schema = 'silver' AND table_name = '{serie}' AND constraint_name = '{PK}'
            ORDER BY ordinal_position
            """
        ).collect()
    ]
    if colunas_pk != [CHAVE]:
        partes.append(
            f"chave primária {PK}: coluna esperada {CHAVE}, achada {', '.join(colunas_pk) or 'nenhuma'}"
        )
if partes:
    falhas.append("V4 " + "; ".join(partes))

# V5: o registro de mudanças está ligado.
propriedades = spark.sql(f"DESCRIBE DETAIL {SILVER}").first()["properties"] or {}
cdf = propriedades.get("delta.enableChangeDataFeed")
if cdf != "true":
    falhas.append(f"V5 delta.enableChangeDataFeed = {cdf if cdf is not None else 'não definido'} (esperado true)")

# O histórico e a linha da R4 saem antes de a falha ser levantada, para o MERGE aparecer numa execução vermelha.
print("DESCRIBE HISTORY: versão, operação, inseridas, atualizadas")
for h in spark.sql(f"DESCRIBE HISTORY {SILVER}").orderBy("version").collect():
    m = h["operationMetrics"] or {}
    ins, upd = m.get("numTargetRowsInserted"), m.get("numTargetRowsUpdated")
    print(
        f"  v{h['version']}  {h['operation']}  "
        f"{mil(int(ins)) if ins is not None else '-'}  {mil(int(upd)) if upd is not None else '-'}"
    )

r4_n = um(f"SELECT count(*) FROM {SILVER} WHERE fora_da_faixa_medida")
print(f"R4 fora da faixa medida ({FAIXA_TXT}): {mil(r4_n)}")
if r4_n:
    ex = spark.sql(
        f"""
        SELECT date_format({CHAVE}, 'dd/MM/yyyy') AS d, CAST({VALOR} AS STRING) AS x
        FROM {SILVER} WHERE fora_da_faixa_medida ORDER BY {CHAVE} LIMIT {MAX_EXEMPLOS}
        """
    ).collect()
    plural = "linha" if r4_n == 1 else "linhas"
    print(
        f"AVISO R4: {mil(r4_n)} {plural} fora da faixa medida ({FAIXA_TXT}); ex.: "
        + "; ".join(f"{e['d']} {e['x']}" for e in ex)
    )

if falhas:
    raise Exception(
        f"{len(falhas)} falha(s) na conferência da Silver ({SILVER}):\n" + "\n".join(f"  {f}" for f in falhas)
    )

# Última linha da execução: só chega aqui com V1 a V5 passando.
total, primeira, ultima = spark.sql(
    f"SELECT count(*), date_format(min({CHAVE}), 'dd/MM/yyyy'), date_format(max({CHAVE}), 'dd/MM/yyyy') FROM {SILVER}"
).first()
print(
    f"OK: {SILVER} com {mil(total)} linhas ({primeira} a {ultima}); "
    f"{mil(feito_ins)} inseridas e {mil(feito_upd)} atualizadas; V1 a V5 conferidas"
)
