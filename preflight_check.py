"""
Preflight Check for BigQuery Excel Loader

USO:
    python preflight_check.py           # Valida solo archivos locales y estructura (modo simple)
    python preflight_check.py --simple-mode  # Igual que arriba, modo simple explícito
    python preflight_check.py --bq-mode      # Además compara el esquema local contra la tabla real en BigQuery

REQUISITOS:
    - Tener configurado config.yaml y el archivo Excel de prueba
    - Para --bq-mode: tener el archivo de credenciales de Service Account y acceso a BigQuery

El script reporta paso a paso el estado de la validación y detalla cualquier error encontrado.
"""
import os
import sys
import subprocess
import argparse

def check_dependencies():
    print("Step 1: Checking Python environment and dependencies...")
    try:
        import pandas
        import yaml
        import openpyxl
        print("  ✔ Required Python packages are installed.")
    except ImportError as e:
        print(f"  ✖ Missing package: {e.name}. Please install all dependencies from requirements.txt.")
        sys.exit(1)

def load_config():
    print("Step 2: Checking configuration file (config.yaml)...")
    if not os.path.exists("config.yaml"):
        print("  ✖ config.yaml not found in the current directory.")
        sys.exit(1)
    else:
        print("  ✔ config.yaml found.")
    import yaml as _yaml
    with open("config.yaml", "r", encoding="utf-8") as f:
        config_yaml = _yaml.safe_load(f)
    return config_yaml

def check_excel_file(config_yaml):
    print("Step 3: Checking Excel file path in config.yaml...")
    excel_path = config_yaml.get("config", {}).get("source_excel_path")
    if not excel_path:
        print("  ✖ source_excel_path not defined in config.yaml.")
        sys.exit(1)
    if not os.path.exists(excel_path):
        print(f"  ✖ Excel file '{excel_path}' not found.")
        sys.exit(1)
    else:
        print(f"  ✔ Excel file '{excel_path}' found.")
    return excel_path

def check_columns_section(config_yaml):
    print("Step 4: Checking columns section in config.yaml...")
    columns = config_yaml.get("columns")
    if not columns or not isinstance(columns, dict):
        print("  ✖ 'columns' section missing or invalid in config.yaml.")
        sys.exit(1)
    else:
        print(f"  ✔ Columns section found with {len(columns)} columns: {', '.join(columns.keys())}")
    return columns

def check_excel_sheet_and_columns(excel_path, config_yaml, columns):
    print("Step 5: Checking Excel sheet and columns...")
    import pandas as pd
    sheet_name = config_yaml.get("config", {}).get("source_sheet_name")
    try:
        df = pd.read_excel(excel_path, sheet_name=sheet_name)
        print(f"  ✔ Excel sheet '{sheet_name}' loaded successfully. Rows: {len(df)}, Columns: {len(df.columns)}")
    except Exception as e:
        print(f"  ✖ Failed to load Excel sheet '{sheet_name}': {e}")
        sys.exit(1)
    missing = [c for c in columns if c not in df.columns]
    extra = [c for c in df.columns if c not in columns]
    if missing:
        print(f"  ✖ Missing columns in Excel: {', '.join(missing)}")
        sys.exit(1)
    else:
        print("  ✔ All required columns are present in the Excel file.")
    if extra:
        print(f"  ⚠ Warning: Extra columns in Excel will be ignored: {', '.join(extra)}")

def run_main_py_test():
    print("Step 6: Running main.py in test mode for full validation...")
    env = os.environ.copy()
    env["TEST_SMOKE"] = "1"
    result = subprocess.run([sys.executable, 'main.py'], input='1\n', text=True, capture_output=True, env=env)
    print("\n========== main.py output (test mode) ==========")
    print(result.stdout)
    if result.returncode == 0:
        print("========== Preflight check successful ==========")
        print("Your configuration and data file are correct. You can proceed with the real load.")
    else:
        print("========== Preflight check failed ==========")
        print("Review the following error from main.py:\n")
        print(result.stderr)
        sys.exit(1)

def check_bq_schema(config_yaml, columns):
    print("\nStep 7: Validating schema against BigQuery table...")
    try:
        from google.cloud import bigquery
    except ImportError:
        print("  ✖ google-cloud-bigquery package is not installed. Please add it to requirements.txt and install.")
        sys.exit(1)
    conf = config_yaml["config"]
    sa_path = conf.get("service_account_json")
    if not sa_path or not os.path.exists(sa_path):
        print(f"  ✖ Service Account JSON not found: {sa_path}")
        sys.exit(1)
    project_id = conf["project_id"]
    dataset_id = conf["dataset_id"]
    table_id = conf["table_id"]
    print(f"  Connecting to BigQuery table: {project_id}.{dataset_id}.{table_id}")
    client = bigquery.Client.from_service_account_json(sa_path, project=project_id)
    table_ref = client.dataset(dataset_id).table(table_id)
    table = client.get_table(table_ref)
    bq_schema = {field.name: field.field_type for field in table.schema}
    print(f"  BigQuery table has {len(bq_schema)} columns: {', '.join(bq_schema.keys())}")
    # Comparar nombres y tipos
    local_schema = columns
    missing_in_bq = [c for c in local_schema if c not in bq_schema]
    extra_in_bq = [c for c in bq_schema if c not in local_schema]
    type_mismatches = [c for c in local_schema if c in bq_schema and bq_schema[c].upper() != local_schema[c].upper()]
    if missing_in_bq:
        print(f"  ✖ Columns defined locally but missing in BigQuery: {', '.join(missing_in_bq)}")
    if extra_in_bq:
        print(f"  ⚠ Columns present in BigQuery but not in local config: {', '.join(extra_in_bq)}")
    if type_mismatches:
        print("  ✖ Columns with type mismatch:")
        for c in type_mismatches:
            print(f"    - {c}: local={local_schema[c]}, bq={bq_schema[c]}")
    if not missing_in_bq and not type_mismatches:
        print("  ✔ Local schema matches BigQuery table structure.")
    else:
        print("  ✖ Schema differences found. Please review before loading data.")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="Preflight check for BigQuery Excel Loader")
    parser.add_argument('--simple-mode', action='store_true', help='Run preflight check without BigQuery validation (default)')
    parser.add_argument('--bq-mode', action='store_true', help='Run preflight check with BigQuery schema validation')
    args = parser.parse_args()
    mode = 'bq' if args.bq_mode else 'simple'

    print("========== Preflight Check: BigQuery Excel Loader ==========")
    if mode == "simple":
        print("This process will validate your configuration, Excel file, and schema before running a real load.")
        print("No data will be uploaded to BigQuery and no credentials are required.\n")
    else:
        print("This process will validate your configuration, Excel file, schema, and compare with the actual BigQuery table structure.\n")

    check_dependencies()
    config_yaml = load_config()
    excel_path = check_excel_file(config_yaml)
    columns = check_columns_section(config_yaml)
    check_excel_sheet_and_columns(excel_path, config_yaml, columns)
    run_main_py_test()
    if mode == 'bq':
        check_bq_schema(config_yaml, columns)

if __name__ == "__main__":
    main()
