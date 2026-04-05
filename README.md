# Carga manual de datos desde Excel a BigQuery con validación previa

Este proyecto permite cargar manualmente datos desde un archivo Excel (.xlsx) a una tabla de BigQuery, asegurando la calidad y compatibilidad de los datos mediante una validación previa exhaustiva.

## Flujo recomendado

1. **Preparar archivos:**
   - Crear `config.yaml` con la configuración de conexión, tabla destino y esquema esperado.
   - Preparar el archivo Excel con los datos a cargar y la hoja correspondiente.
   - (Para carga real) Obtener el archivo de credenciales de Service Account de GCP con permisos sobre BigQuery.

2. **Validar antes de cargar:**
   - Ejecutar la validación previa para detectar errores de configuración, formato o compatibilidad antes de intentar la carga real.
   - Modo simple (solo archivos locales):
     ```bash
     python preflight_check.py --simple-mode
     ```
   - Modo BigQuery (valida también contra la tabla real):
     ```bash
     python preflight_check.py --bq-mode
     ```

3. **Cargar los datos a BigQuery:**
   - Si la validación es exitosa, ejecutar:
     ```bash
     python main.py
     ```
   - El script solicitará confirmación antes de cargar y usará los parámetros definidos en `config.yaml`.

## Ejemplo de config.yaml

```yaml
config:
  project_id: el-proyecto-gcp
  dataset_id: el_dataset
  table_id: la_tabla_destino
  write_disposition: WRITE_TRUNCATE  # WRITE_APPEND o WRITE_TRUNCATE
  service_account_json: credenciales.json
  source_excel_path: datos.xlsx
  source_sheet_name: Hoja1

columns:
  id: INTEGER
  nombre: STRING
  fecha_registro: DATETIME
  activo: BOOL
  monto: FLOAT
```

## Archivos principales

- `main.py`: Script principal para la carga manual de datos a BigQuery.
- `preflight_check.py`: Validación previa de configuración, datos y compatibilidad.
- `config.yaml`: Configuración editable por el usuario (conexión, tabla, esquema, archivos).
- `CHANGELOG.md`: Registro de cambios.
- `v0.1.0`: Marcador de versión.

## Requisitos

- Python 3.8+
- Dependencias:
 - pandas
 - google-cloud-bigquery
 - pyyaml
 - openpyxl
- Instalar dependencias:
  ```bash
  pip install -r requirements.txt
  ```

## Notas importantes

- La validación previa ayuda a evitar errores de carga y pérdida de datos.
- En modo simple no se requiere acceso a BigQuery ni credenciales.
- En modo BigQuery se requiere acceso a la tabla destino y el archivo de credenciales.
- El proceso es manual y controlado: el usuario revisa y confirma antes de cargar.