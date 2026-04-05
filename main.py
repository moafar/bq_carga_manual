# -*- coding: utf-8 -*-
"""BQ_Carga_manual

Este script carga un archivo Excel a BigQuery.
Requiere:
- Configuración inicial (proyecto, dataset y tabla de BigQuery)
- Método de escritura: WRITE_TRUNCATE o WRITE_APPEND
- Archivo Excel con datos a cargar
- Archivo Yaml con esquema definido
- Archivo Json de cuenta de servicio GCP

"""

import os
import yaml
import pandas as pd
from datetime import datetime
from google.cloud import bigquery

# =======================
# Helpers
# =======================
def log(msg: str):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

def die(msg: str):
    raise RuntimeError(msg)


# =======================
# 1) Cargar configuración y esquema desde config.yaml
# =======================
CONFIG_PATH = "config.yaml"
if not os.path.exists(CONFIG_PATH):
    die(f"No existe el archivo de configuración: {CONFIG_PATH}")


with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config_yaml = yaml.safe_load(f)

if "config" not in config_yaml or "columns" not in config_yaml:
    die("El archivo config.yaml debe tener las secciones 'config' y 'columns'")

conf = config_yaml["config"]
schema_yaml = config_yaml["columns"]

PROJECT_ID = conf["project_id"]
DATASET_ID = conf["dataset_id"]
TABLE_ID = conf["table_id"]
WRITE_DISPOSITION = conf["write_disposition"]
SERVICE_ACCOUNT_JSON = conf["service_account_json"]
SOURCE_EXCEL_PATH = conf["source_excel_path"]
SOURCE_SHEET_NAME = conf["source_sheet_name"]
SCHEMA_YAML_PATH = conf.get("schema_yaml_path", "")
TABLE_FQN = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"

log("Parámetros de carga configurados desde config.yaml")

# =======================
# 2) Mostrar configuración y confirmar
# =======================
log("Configuración fija del script")

print("\nCONFIGURACIÓN DE EJECUCIÓN")
print("-" * 80)
print("Proyecto           :", PROJECT_ID)
print("Dataset            :", DATASET_ID)
print("Tabla              :", TABLE_ID)
print("Destino BQ         :", TABLE_FQN)
print("Archivo origen     :", SOURCE_EXCEL_PATH)
print("Hoja Excel         :", SOURCE_SHEET_NAME)
print("Schema YAML        :", SCHEMA_YAML_PATH)
print("Service Account    :", SERVICE_ACCOUNT_JSON)
print("-" * 80)

print("\n*** MÉTODO DE ESCRITURA EN BIGQUERY ***")
print("WRITE_DISPOSITION =", WRITE_DISPOSITION)
if WRITE_DISPOSITION == "WRITE_TRUNCATE":
    print("\n⚠️  ATENCIÓN: *WRITE_TRUNCATE* BORRA COMPLETAMENTE la tabla antes de cargar.⚠️")
else:
    print("\nWRITE_APPEND agrega filas sin borrar datos existentes.")

continuar = input("Digite 1 para continuar, cualquier otra tecla para abortar: ")

if continuar != "1":
    die("Carga abortada por usuario")


# =======================
# 3) Autenticación (omitida en modo smoke test)
# =======================
if os.environ.get("TEST_SMOKE") == "1":
    log("[SMOKE TEST] Autenticación omitida")
    client = None
else:
    log("Configurando autenticación con Service Account")
    if not os.path.exists(SERVICE_ACCOUNT_JSON):
        die(f"No existe el JSON de la Service Account: {SERVICE_ACCOUNT_JSON}")
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = SERVICE_ACCOUNT_JSON
    client = bigquery.Client(project=PROJECT_ID)
    client.query("SELECT 1").result()
    log("Autenticación BigQuery verificada (jobs.create OK)")


# =======================
# 4) Esquema ya cargado desde config.yaml
# =======================
log(f"Esquema leído con {len(schema_yaml)} campos desde config.yaml")

# =======================
# 5) Construir SCHEMA_BQ dinámicamente
# =======================
TYPE_MAP = {
    "STRING": "STRING",
    "FLOAT": "FLOAT64",
    "FLOAT64": "FLOAT64",
    "INTEGER": "INT64",
    "INT": "INT64",
    "INT64": "INT64",
    "DATETIME": "DATETIME",
    "TIMESTAMP": "TIMESTAMP",
    "BOOLEAN": "BOOL",
    "BOOL": "BOOL",
}

SCHEMA_BQ = []
EXPECTED_COLS = []

for col, typ in schema_yaml.items():
    typ_u = str(typ).upper().strip()
    if typ_u not in TYPE_MAP:
        die(f"Tipo no soportado en schema YAML: {col}: {typ_u}")
    SCHEMA_BQ.append(bigquery.SchemaField(col, TYPE_MAP[typ_u]))
    EXPECTED_COLS.append(col)

log("SCHEMA_BQ construido correctamente")

print("\nSCHEMA_BQ:")
print("-" * 80)
for field in SCHEMA_BQ:
    print(f"- {field.name}: {field.field_type}")

# =======================
# 6) Leer Excel
# =======================
log("Leyendo archivo Excel")

if not os.path.exists(SOURCE_EXCEL_PATH):
    die(f"No existe el Excel de origen: {SOURCE_EXCEL_PATH}")

df = pd.read_excel(SOURCE_EXCEL_PATH, sheet_name=SOURCE_SHEET_NAME)

log(f"Excel leído: {len(df)} filas, {len(df.columns)} columnas")

# =======================
# 7) Validación de columnas
# =======================
log("Validando columnas contra esquema")

missing = [c for c in EXPECTED_COLS if c not in df.columns]
extra   = [c for c in df.columns if c not in EXPECTED_COLS]

if missing:
    print("\nERROR: faltan columnas requeridas:")
    for c in missing:
        print(" -", c)
    die("Carga abortada por columnas faltantes")

if extra:
    log("Aviso: columnas extra serán ignoradas")
    for c in extra:
        print(" -", c)

df = df[EXPECTED_COLS].copy()
log("Columnas validadas y ordenadas")

# =======================
# 8) Casting por tipo (desde YAML)
# =======================
log("Aplicando casting de tipos")

for col, typ in schema_yaml.items():
    typ_u = typ.upper()

    if typ_u in ("FLOAT", "FLOAT64"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    elif typ_u in ("INTEGER", "INT", "INT64"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")

    elif typ_u == "DATETIME":
        df[col] = pd.to_datetime(df[col], errors="coerce")

    elif typ_u == "TIMESTAMP":
        df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)

    elif typ_u == "STRING":
        df[col] = df[col].astype("string")

    elif typ_u in ("BOOLEAN", "BOOL"):
        df[col] = df[col].astype("boolean")

log("Casting completado")

# =======================
# 9) Resumen rápido de calidad
# =======================
log("Resumen de nulos (top 10)")
nulls = (df.isna().mean() * 100).sort_values(ascending=False).head(10)
for c, pct in nulls.items():
    print(f" - {c}: {pct:.2f}% nulos")

# =======================
# 10) Carga a BigQuery (omitida en modo smoke test)
# =======================
if os.environ.get("TEST_SMOKE") == "1":
    log("[SMOKE TEST] Carga a BigQuery omitida")
else:
    log("Iniciando carga a BigQuery")
    job_config = bigquery.LoadJobConfig(
        schema=SCHEMA_BQ,
        write_disposition=WRITE_DISPOSITION,
    )
    job = client.load_table_from_dataframe(df, TABLE_FQN, job_config=job_config)
    job.result()
    log(f"Carga finalizada: {job.output_rows} filas en {TABLE_FQN}")
