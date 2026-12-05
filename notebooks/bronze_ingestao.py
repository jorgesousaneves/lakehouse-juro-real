# Databricks notebook source
# MAGIC %md
# MAGIC Extração (SGS -> landing) e carga (landing -> Bronze) de **uma** série por execução.
# MAGIC
# MAGIC Decisões de `specs/bronze.md`:
# MAGIC - B1: um notebook; o que muda entre séries mora em `SERIES`, sem desvio por série.
# MAGIC - B2: parâmetros validados antes de criar qualquer coisa, todos os problemas de uma vez.
# MAGIC - B3: catálogo, schema e volumes, nesta ordem.
# MAGIC - B4: uma fatia por ano; confere o calendário antes de gravar; falha por ano.
# MAGIC - B5: pré-condição da landing antes da carga, com os dois valores de `extrair`.
# MAGIC - B6: Auto Loader, 1 linha = 1 registro, sem alterar nenhum valor.
# MAGIC - B7: um checkpoint por série; a 2ª carga seguida grava 0 linhas.
# MAGIC - B8: conferências C1 a C6 depois da escrita; qualquer falha deixa a execução vermelha.
# MAGIC
# MAGIC Célula Markdown, e não docstring: em notebook, um texto solto é impresso como saída (execução 0, 05/12/2026).

# COMMAND ----------

# Nomes (spec: Nomes). CATALOGO e TOPICO são declarados uma vez; o resto é montado a partir deles.
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone

import requests
from pyspark.sql import functions as F

CATALOGO = "juro_real"
TOPICO = "sgs"
SCHEMA = "bronze"

SERIES = {
    "selic_meta": {"codigo": 432, "periodicidade": "diaria", "ano_minimo": 2000},
    "ipca": {"codigo": 433, "periodicidade": "mensal", "ano_minimo": 1980},
}

URL_SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
TENTATIVAS = 5  # esperas de 1, 2, 4 e 8 s entre as 5 tentativas
TIMEOUT_S = 60
PAUSA_ENTRE_ANOS_S = 1
CORPO_MAX = 300

# COMMAND ----------

# B2: widgets e validação. Nada é criado nem chamado antes de passar por aqui.
dbutils.widgets.dropdown("serie", next(iter(SERIES)), list(SERIES), "serie")
dbutils.widgets.text("ano_inicio", "2014", "ano_inicio")
dbutils.widgets.text("ano_fim", "2025", "ano_fim")
dbutils.widgets.dropdown("extrair", "sim", ["sim", "nao"], "extrair")

serie = dbutils.widgets.get("serie")
ano_inicio = dbutils.widgets.get("ano_inicio")
ano_fim = dbutils.widgets.get("ano_fim")
extrair = dbutils.widgets.get("extrair")


def validar_parametros(serie, ano_inicio, ano_fim, extrair):
    """Devolve a lista de problemas (uma linha cada); vazia se tudo é válido."""
    problemas = []
    serie_ok = serie in SERIES
    inicio_ok = re.fullmatch(r"[0-9]{4}", ano_inicio) is not None
    fim_ok = re.fullmatch(r"[0-9]{4}", ano_fim) is not None
    if not serie_ok:
        problemas.append(f"serie inválida: {serie!r} (esperado: {' ou '.join(SERIES)})")
    if not inicio_ok:
        problemas.append(f"ano_inicio inválido: {ano_inicio!r} (esperado: 4 dígitos)")
    if not fim_ok:
        problemas.append(f"ano_fim inválido: {ano_fim!r} (esperado: 4 dígitos)")
    if extrair not in ("sim", "nao"):
        problemas.append(f"extrair inválido: {extrair!r} (esperado: sim ou nao)")
    if inicio_ok and fim_ok:
        corrente = datetime.now(timezone.utc).year
        if int(ano_inicio) > int(ano_fim):
            problemas.append(f"ano_inicio {ano_inicio} maior que ano_fim {ano_fim}")
        if int(ano_fim) >= corrente:
            problemas.append(f"ano_fim {ano_fim} não é menor que o ano corrente ({corrente}, UTC)")
        if serie_ok and int(ano_inicio) < SERIES[serie]["ano_minimo"]:
            problemas.append(
                f"ano_inicio {ano_inicio} menor que o mínimo da série {serie} ({SERIES[serie]['ano_minimo']})"
            )
    return problemas


_problemas = validar_parametros(serie, ano_inicio, ano_fim, extrair)
if _problemas:
    raise Exception(f"parâmetros inválidos ({len(_problemas)}):\n" + "\n".join(f"  {p}" for p in _problemas))

CFG = SERIES[serie]
ANO_INICIO = int(ano_inicio)
ANO_FIM = int(ano_fim)
ANOS = list(range(ANO_INICIO, ANO_FIM + 1))

LANDING_RAIZ = f"/Volumes/{CATALOGO}/{SCHEMA}/landing"
LANDING = f"{LANDING_RAIZ}/{TOPICO}/{serie}"
CHECKPOINT = f"/Volumes/{CATALOGO}/{SCHEMA}/checkpoints/{TOPICO}/{serie}"
TABELA = f"{CATALOGO}.{SCHEMA}.{serie}_raw"


def mil(n):
    """Milhar com ponto."""
    return f"{n:,}".replace(",", ".")


print(f"serie={serie} ano_inicio={ano_inicio} ano_fim={ano_fim} extrair={extrair}")

# COMMAND ----------

# B3: estrutura que a camada usa, nesta ordem (schema num catálogo inexistente dá NO_SUCH_CATALOG_EXCEPTION).
# Num laço, para nenhum `spark.sql` ser a última expressão da célula (ela seria exibida como saída).
for comando in [
    f"CREATE CATALOG IF NOT EXISTS {CATALOGO}",
    f"CREATE SCHEMA IF NOT EXISTS {CATALOGO}.{SCHEMA}",
    f"CREATE VOLUME IF NOT EXISTS {CATALOGO}.{SCHEMA}.landing",
    f"CREATE VOLUME IF NOT EXISTS {CATALOGO}.{SCHEMA}.checkpoints",
]:
    spark.sql(comando)

# COMMAND ----------

# B4: extração. Funções genéricas; o que muda entre séries vem de CFG.


class FalhaAno(Exception):
    """Falha de um ano: a mensagem já é o texto final para o resumo."""


def dias_esperados(cfg, ano):
    """Calendário: 12 na série mensal; 365 ou 366 na diária."""
    if cfg["periodicidade"] == "mensal":
        return 12
    bissexto = ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0)
    return 366 if bissexto else 365


def baixar(cfg, ano):
    """Devolve os bytes da resposta. Retry em 429, 5xx, timeout e queda de conexão; 4xx falha na hora."""
    params = {
        "formato": "json",
        "dataInicial": f"01/01/{ano}",
        "dataFinal": f"31/12/{ano}",
    }
    ultimo_erro = None
    for tentativa in range(TENTATIVAS):
        try:
            r = requests.get(URL_SGS.format(codigo=cfg["codigo"]), params=params, timeout=TIMEOUT_S)
            if r.status_code == 200:
                return r.content
            if r.status_code == 429 or r.status_code >= 500:
                ultimo_erro = f"HTTP {r.status_code}"
            else:
                raise FalhaAno(f"HTTP {r.status_code}: {r.text[:CORPO_MAX]}")
        except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError) as e:
            ultimo_erro = f"{type(e).__name__}: {e}"
        if tentativa < TENTATIVAS - 1:
            time.sleep(2**tentativa)
    raise FalhaAno(f"falhou {TENTATIVAS} vezes; último erro: {ultimo_erro}")


def validar_ano(conteudo, cfg, ano):
    """D1: confere o calendário antes de gravar. Devolve o número de registros ou levanta FalhaAno."""
    try:
        registros = json.loads(conteudo)
    except ValueError:
        registros = None
    if not isinstance(registros, list):
        raise FalhaAno(f"não respondeu uma lista JSON: {conteudo[:CORPO_MAX].decode('utf-8', 'replace')}")
    esperado = dias_esperados(cfg, ano)
    if len(registros) != esperado:
        raise FalhaAno(f"esperado {esperado} registros (calendário), vieram {len(registros)}; nada gravado")
    datas = [r["data"] for r in registros]
    vistas, repetidas = set(), []
    for d in datas:
        if d in vistas:
            repetidas.append(d)
        vistas.add(d)
    if repetidas:
        raise FalhaAno(f"{len(repetidas)} datas repetidas (ex.: {repetidas[0]}); nada gravado")
    fora = [d for d in datas if datetime.strptime(d, "%d/%m/%Y").year != ano]
    if fora:
        raise FalhaAno(f"{len(fora)} datas fora de {ano} (ex.: {fora[0]}); nada gravado")
    return len(registros)


def extrair_ano(cfg, ano):
    """Baixa, confere e grava `ano=AAAA/dados.json` (sobrescreve). Devolve (esperado, recebidos)."""
    conteudo = baixar(cfg, ano)
    recebidos = validar_ano(conteudo, cfg, ano)
    pasta = f"{LANDING}/ano={ano}"
    os.makedirs(pasta, exist_ok=True)
    with open(f"{pasta}/dados.json", "wb") as f:
        f.write(conteudo)
    return recebidos


if extrair == "sim":
    print("\n[extração]")
    print("ano   esperado  recebidos  situação")
    falhas = {}
    total_registros = 0
    for i, ano in enumerate(ANOS):
        esperado = dias_esperados(CFG, ano)
        try:
            recebidos = extrair_ano(CFG, ano)
            total_registros += recebidos
            print(f"{ano:<6}{esperado:>8}  {recebidos:>9}  gravado")
        except FalhaAno as e:
            falhas[ano] = str(e)
            print(f"{ano:<6}{esperado:>8}  {'-':>9}  falhou")
        except Exception as e:
            falhas[ano] = f"{type(e).__name__}: {e}"
            print(f"{ano:<6}{esperado:>8}  {'-':>9}  falhou")
        if i < len(ANOS) - 1:
            time.sleep(PAUSA_ENTRE_ANOS_S)
    if falhas:
        detalhe = ", ".join(f"{a} ({m})" for a, m in falhas.items())
        raise Exception(f"{len(falhas)} de {len(ANOS)} anos falharam: {detalhe}")
    print(
        f"OK: {len(ANOS)} de {len(ANOS)} anos, {mil(total_registros)} registros, "
        f"{len(ANOS)} arquivos em {LANDING}/"
    )
else:
    print("\n[extração]")
    print("extrair=nao: usando o que já está na landing")

# COMMAND ----------

# B5: pré-condição da carga. Roda com os dois valores de `extrair`.
ARQUIVO = "dados.json"
PERIODO = f"{ANO_INICIO}–{ANO_FIM}"


def checar_landing(landing, anos):
    """Uma linha por problema, na ordem da spec. Lista vazia = landing pronta."""
    entradas = sorted(os.listdir(landing)) if os.path.isdir(landing) else []
    if not entradas:
        return ["landing vazia"]
    faltando, sem_arquivo, fora_periodo, nome_estranho = [], [], [], []
    anos_vistos = set()
    for nome in entradas:
        m = re.fullmatch(r"ano=([0-9]{4})", nome)
        if m is None or not os.path.isdir(f"{landing}/{nome}"):
            nome_estranho.append(f"nome inesperado: {nome}")
            continue
        ano = int(m.group(1))
        anos_vistos.add(ano)
        conteudo = sorted(os.listdir(f"{landing}/{nome}"))
        if ano not in anos:
            if conteudo:
                fora_periodo.extend(
                    f"ano fora do período {PERIODO}: {nome}/{c}" for c in conteudo
                )
            else:
                fora_periodo.append(f"ano fora do período {PERIODO}: {nome}/")
            continue
        if ARQUIVO not in conteudo:
            sem_arquivo.append(f"{nome}/ sem {ARQUIVO}")
        for c in conteudo:
            if c != ARQUIVO:
                nome_estranho.append(f"nome inesperado: {nome}/{c}")
    faltando = [f"ano={a}" for a in anos if a not in anos_vistos]
    problemas = []
    if faltando:
        problemas.append(f"faltam anos: {', '.join(faltando)}")
    return problemas + sem_arquivo + fora_periodo + nome_estranho


print("\n[pré-condição]")
_problemas = checar_landing(LANDING, ANOS)
if _problemas:
    raise Exception(
        f"landing não está pronta para a Bronze (pasta: {LANDING}):\n" + "\n".join(f"  {p}" for p in _problemas)
    )
print(f"OK: landing pronta: ano={ANO_INICIO} a ano={ANO_FIM}, {len(ANOS)} arquivos {ARQUIVO}")

# COMMAND ----------

# B6 e B7: carga com o Auto Loader. Um checkpoint por série; a 2ª execução seguida lê 0 arquivos.
antes = spark.table(TABELA).count() if spark.catalog.tableExists(TABELA) else 0

leitura = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "json")
    .option("multiLine", "true")  # o arquivo é uma lista JSON em várias linhas, não JSON Lines
    .option("encoding", "UTF-8")  # encoding declarado, não adivinhado
    .option("cloudFiles.inferColumnTypes", "true")  # só os tipos que o próprio JSON declara (texto continua texto)
    .option("cloudFiles.schemaLocation", f"{CHECKPOINT}/_schema")  # onde o Auto Loader guarda o schema
    .option("cloudFiles.partitionColumns", "ano")  # `ano` vem da pasta ano=AAAA (D4)
    .option("pathGlobFilter", ARQUIVO)  # só dados.json; qualquer outro nome é ignorado
    .load(LANDING)
    .withColumn("_ingested_at", F.current_timestamp())
    .withColumn("_source_file", F.col("_metadata.file_path"))
)

consulta = (
    leitura.writeStream.option("checkpointLocation", CHECKPOINT)
    .trigger(availableNow=True)  # processa o que há e termina
    .toTable(TABELA)
)
consulta.awaitTermination()  # antes de contar, senão a contagem vem antes da escrita

depois = spark.table(TABELA).count()
print("\n[carga]")
print(f"{serie}_raw: nesta execução {mil(depois - antes)} linhas; total {mil(depois)} linhas")

# COMMAND ----------

# B8: conferências, depois da escrita. Comparam a tabela com a landing relida e com o calendário.
print("\n[conferências]")


def relativo(caminho):
    """Caminho de `_source_file` relativo à landing da série (ex.: ano=2017/dados.json)."""
    i = caminho.find(LANDING)
    return caminho[i + len(LANDING) + 1 :] if i >= 0 else caminho


def contar_arquivo(caminho):
    """Registros (data, valor) do arquivo relido da landing, contando repetições."""
    with open(caminho, "rb") as f:
        registros = json.loads(f.read().decode("utf-8"))
    return Counter((r.get("data"), r.get("valor")) for r in registros)


esperados = [f"ano={a}/{ARQUIVO}" for a in ANOS]
tabela = spark.table(TABELA)

linhas = tabela.select("_source_file", "data", "valor").collect()
na_tabela = {rel: Counter() for rel in esperados}
arquivos_na_tabela = set()
for r in linhas:
    rel = relativo(r["_source_file"])
    arquivos_na_tabela.add(rel)
    na_tabela.setdefault(rel, Counter())[(r["data"], r["valor"])] += 1

por_arquivo = {
    relativo(r["_source_file"]): r
    for r in (
        tabela.groupBy("_source_file")
        .agg(
            F.count(F.lit(1)).alias("linhas"),
            # C4 em texto e null-safe: um CAST de lixo falharia em ANSI; aqui o nulo vira violação
            F.count(F.when(~F.col("ano").cast("string").eqNullSafe(F.substring("data", 7, 4)), 1)).alias("c4"),
            F.count(F.when(F.col("_rescued_data").isNotNull(), 1)).alias("c5"),
            F.min(F.when(F.col("_rescued_data").isNotNull(), F.col("_rescued_data"))).alias("c5_exemplo"),
            F.count(
                F.when(F.col("data").contains("�") | F.col("valor").contains("�"), 1)
            ).alias("c6"),
        )
        .collect()
    )
}

falhas = {"C1": [], "C2": [], "C3": [], "C4": [], "C5": [], "C6": []}
print("ano   calendario  no_arquivo  na_bronze  bate")
for ano, rel in zip(ANOS, esperados):
    calendario = dias_esperados(CFG, ano)
    arq = contar_arquivo(f"{LANDING}/{rel}")
    tab = na_tabela[rel]
    n_arq, n_tab = sum(arq.values()), sum(tab.values())
    so_tabela, so_arquivo = sum((tab - arq).values()), sum((arq - tab).values())
    c1_ok = so_tabela == 0 and so_arquivo == 0 and n_tab == n_arq
    c3_ok = n_tab == calendario
    print(f"{ano:<6}{calendario:>10}  {n_arq:>10}  {n_tab:>9}  {'sim' if c1_ok and c3_ok else 'não'}")
    if not c1_ok:
        falhas["C1"].append(
            f"C1 {rel}: tabela {n_tab} linhas, arquivo {n_arq} registros; {so_tabela} na tabela e não no arquivo, "
            f"{so_arquivo} no arquivo e não na tabela (esperado 0 e 0)"
        )
    if not c3_ok:
        falhas["C3"].append(f"C3 {rel}: {n_tab} linhas, calendário {calendario}")
    agg = por_arquivo.get(rel)
    if agg is not None:
        if agg["c4"]:
            falhas["C4"].append(
                f"C4 {rel}: {agg['c4']} linhas com ano nulo ou diferente do ano da data (esperado 0)"
            )
        if agg["c5"]:
            falhas["C5"].append(
                f"C5 {rel}: {agg['c5']} linhas com _rescued_data (esperado 0); "
                f"exemplo: {agg['c5_exemplo'][:CORPO_MAX]}"
            )
        if agg["c6"]:
            falhas["C6"].append(f"C6 {rel}: {agg['c6']} linha com � em data ou valor (esperado 0)")

# C2: a landing é listada de novo aqui, sem depender da pré-condição (correção de 05/12/2026).
na_landing = {
    f"{nome}/{ARQUIVO}"
    for nome in os.listdir(LANDING)
    if re.fullmatch(r"ano=[0-9]{4}", nome) and os.path.isfile(f"{LANDING}/{nome}/{ARQUIVO}")
}
faltam = sorted(na_landing - arquivos_na_tabela)
sobram = sorted(arquivos_na_tabela - na_landing)
if faltam or sobram:
    falhas["C2"].append(
        f"C2 arquivos na tabela {len(arquivos_na_tabela)}, na landing {len(na_landing)}; "
        f"faltam: {', '.join(faltam) or 'nenhum'}; sobram: {', '.join(sobram) or 'nenhum'}"
    )

print("DESCRIBE HISTORY: versão, operação, linhas gravadas")
for h in spark.sql(f"DESCRIBE HISTORY {TABELA}").orderBy("version").collect():
    gravadas = (h["operationMetrics"] or {}).get("numOutputRows")
    print(f"  v{h['version']}  {h['operation']}  {mil(int(gravadas)) if gravadas is not None else '-'}")

todas = [linha for chave in falhas for linha in falhas[chave]]
if todas:
    raise Exception(
        f"{len(todas)} falha(s) na conferência da Bronze (pasta: {LANDING}):\n" + "\n".join(f"  {l}" for l in todas)
    )

# Última linha da execução: só chega aqui com C1 a C6 passando.
print(
    f"OK: {TABELA} com {mil(depois)} linhas de {len(esperados)} arquivos ({PERIODO}); C1 a C6 conferidas"
)
