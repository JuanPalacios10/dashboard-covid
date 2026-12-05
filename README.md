# Dashboard COVID-19 Colombia

Backend para procesar y analizar los casos positivos de COVID-19 en Colombia.
Incluye la limpieza y normalización del dataset con Pandas, una ingesta por
chunks que no satura la memoria del servidor y un tablero gerencial servido
desde agregados precalculados en MongoDB.

## Estado

- ✅ Ingesta por bloques de 100.000 filas (configurable).
- ✅ Normalización de encabezados a `snake_case` y selección de 15 columnas.
- ✅ Limpieza de fechas, códigos DIVIPOLA, edad, sexo y categorías.
- ✅ Deduplicación global por `id_caso` con memoria acotada.
- ✅ Salida Parquet particionada por año + manifiesto de calidad en JSON.
- ✅ API FastAPI para lanzar y consultar la ingesta.
- ✅ Persistencia MongoDB de casos, KPIs y agregados del tablero.
- ✅ Tablero por año: KPIs históricos, tendencia, territorio, sexo, edad y calor.
- ✅ Proyecciones por año y territorio con backtesting y bandas de incertidumbre.
- ✅ Comparación entre años y entre departamentos (curvas superpuestas y barras).
- ✅ 74 pruebas automatizadas.

## Estructura

```
dashboard-covid/
├── backend/
│   ├── app/
│   │   ├── api/routes.py          # Endpoints de ingesta
│   │   ├── api/kpis.py            # KPIs gerenciales
│   │   ├── api/dashboard.py       # Tablero compuesto preagregado
│   │   ├── api/projections.py     # Proyecciones por año y territorio
│   │   ├── ingestion/
│   │   │   ├── schema.py          # Columnas, tipos y catálogo DANE
│   │   │   ├── cleaner.py         # Normalización y validación por chunk
│   │   │   ├── dedupe.py          # Deduplicación de id_caso
│   │   │   ├── writer.py          # Parquet particionado incremental
│   │   │   ├── dashboard_aggregates.py  # Agregados del tablero
│   │   │   ├── memory.py          # Monitor de RAM
│   │   │   ├── stats.py           # Métricas de calidad
│   │   │   ├── report.py          # Manifiesto JSON
│   │   │   └── pipeline.py        # Orquestador
│   │   ├── services/jobs.py       # Job en segundo plano de la API
│   │   ├── services/kpis.py       # Consulta de KPIs preagregados
│   │   ├── services/dashboard.py  # Consulta de agregados del tablero
│   │   ├── services/projections.py # Modelo y consulta de proyecciones
│   │   ├── config.py              # Configuración por variables de entorno
│   │   ├── database.py            # Conexión y repositorios MongoDB
│   │   └── main.py                # Aplicación FastAPI
│   ├── scripts/ingest_dataset.py  # CLI de ingesta
│   ├── tests/
│   ├── docs/
│   │   ├── diccionario_datos.md
│   │   └── arquitectura_ingesta.md
│   ├── data/                      # Dataset local (no versionado)
│   ├── requirements.txt
│   └── requirements-dev.txt
└── README.md
```

## Requisitos

### Backend

- Python 3.11 o superior (probado con 3.14).
- ~1 GB de RAM disponible para el proceso (con `chunk_size=100.000`).
- MongoDB 6.0 o superior en `mongodb://localhost:27017` (persistencia y autenticación).
- El archivo local `Casos_positivos_de_COVID-19_Colombia.csv` (~1,4 GB).
- La ingesta acepta CSV o JSON Lines (`.json`, `.jsonl`, `.ndjson`).

### Frontend

- Node.js `^20.19.0` o `>=22.12.0` (requisito de Vite 8).
- npm 10 o superior (incluido con Node.js).
- Las dependencias están declaradas en `frontend/package.json` y fijadas en
  `frontend/package-lock.json`.
- Ejecutar `npm install` (o `npm ci`) dentro de `frontend/` para generar
  `node_modules/`; esa carpeta no se versiona (ver `.gitignore`).
- Un navegador moderno (Chrome, Edge, Firefox o Safari recientes).

> `node_modules/`, `dist/` y los archivos `.env` locales se generan en cada
> equipo y no deben subirse al repositorio.

## Instalación

```bash
cd /home/nicolasr/Proyectos/dashboard-covid

python -m venv .venv
source .venv/bin/activate

pip install -r backend/requirements.txt
pip install -r backend/requirements-dev.txt   # solo para pruebas
```

Coloque el dataset en `backend/data/Casos_positivos_de_COVID-19_Colombia.csv`
o configure otra ruta:

```bash
cp backend/.env.example backend/.env
# edite COVID_DATASET_PATH si es necesario
```

Todas las variables usan el prefijo `COVID_`: `COVID_DATASET_PATH`,
`COVID_PROCESSED_DIR`, `COVID_CHUNK_SIZE`, `COVID_MEMORY_LIMIT_MB`,
`COVID_DEDUPLICATE`, `COVID_PARQUET_COMPRESSION`.

## Ejecutar la ingesta

```bash
cd backend

# Ingesta completa; exige --overwrite si ya existe data/processed/casos
python scripts/ingest_dataset.py --overwrite

# Prueba rápida con 20.000 filas
python scripts/ingest_dataset.py --limit-rows 20000 --overwrite

# Ajustar memoria y tamaño de bloque
python scripts/ingest_dataset.py --chunk-size 50000 --memory-limit-mb 512 --overwrite
```

Opciones principales:

| Opción | Descripción |
|---|---|
| `--source` | Ruta del CSV (por defecto `COVID_DATASET_PATH`). |
| `--output-dir` | Directorio de salida (por defecto `backend/data/processed`). |
| `--chunk-size` | Filas por bloque (por defecto 100.000). |
| `--memory-limit-mb` | Umbral máximo de RAM (por defecto 1.024 MB). |
| `--limit-rows` | Procesa solo N filas (pruebas). |
| `--overwrite` | Reemplaza la capa procesada existente. |
| `--no-dedupe` | No deduplica por `id_caso`. |
| `--quiet` | No imprime el progreso por chunk. |

Ejemplo de salida:

```
Ingesta completada
  run_id:           20261023T132729Z-b3b705
  filas leídas:     6,390,971
  filas válidas:    6,390,971
  filas rechazadas: 0
  duplicados:       0
  duración:         81.62 s
  memoria pico:     811.18 MB (límite 1024 MB)
  salida:           backend/data/processed/casos
  manifiesto:       backend/data/processed/manifests/ingesta_....json
```

## Resultado de la capa procesada

```
backend/data/processed/
├── casos/
│   ├── anio=2020/casos.parquet     (1.642.802 filas)
│   ├── anio=2021/casos.parquet     (3.514.639 filas)
│   ├── anio=2022/casos.parquet     (1.187.674 filas)
│   ├── anio=2023/casos.parquet        (42.030 filas)
│   └── anio=2024/casos.parquet         (3.826 filas)
├── rechazados/                     (solo si hay filas descartadas)
└── manifests/
    └── ingesta_<run_id>.json
```

Cada archivo contiene exactamente las 15 columnas finales:

```python
COLUMNAS_FINALES = [
    "fecha_reporte_web",
    "id_caso",
    "fecha_notificacion",
    "codigo_divipola_departamento",
    "nombre_departamento",
    "codigo_divipola_municipio",
    "nombre_municipio",
    "edad",
    "sexo",
    "tipo_contagio",
    "recuperado",
    "fecha_inicio_sintomas",
    "fecha_muerte",
    "fecha_diagnostico",
    "fecha_recuperacion",
]
```

Lectura desde Pandas (la partición aparece como columna virtual `anio`):

```python
import pandas as pd

casos = pd.read_parquet("backend/data/processed/casos")
print(casos.shape)
print(casos.groupby("anio").size())
```

En la corrida de referencia: **6.390.971 filas**, **33 departamentos**,
**1.121 códigos de municipio**, **59 MB** en Parquet (desde 1,4 GB) y
**0 rechazos**. Los detalles de cada transformación están en
[`backend/docs/diccionario_datos.md`](backend/docs/diccionario_datos.md).

## API

MongoDB debe estar disponible en `mongodb://localhost:27017`. Una opción local
con Podman es:

```bash
podman run -d --name covid-mongo \
  -p 27017:27017 \
  -v covid-mongo-data:/data/db \
  docker.io/library/mongo:7
```

```bash
cd backend
uvicorn app.main:app --reload
```

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio. |
| `POST` | `/api/v1/ingesta` | Inicia la ingesta en segundo plano (202). |
| `GET` | `/api/v1/ingesta/estado` | Estado del job y último manifiesto. |
| `GET` | `/api/v1/ingesta/manifiestos?limite=10` | Historial de corridas. |
| `POST` | `/api/v1/auth/register` | Auto-registro de usuario; devuelve JWT y perfil. |
| `POST` | `/api/v1/auth/login` | Inicio de sesión; devuelve JWT y perfil. |
| `GET` | `/api/v1/auth/me` | Perfil del usuario autenticado. |
| `POST` | `/api/v1/auth/users` | Crear usuario (restringido a rol `admin`). |
| `GET` | `/api/v1/kpis/gerenciales?anio=acumulado` | KPIs nacionales preagregados; acepta `acumulado` o `2020`–`2024`; requiere JWT. |
| `GET` | `/api/v1/dashboard?anio=2021&departamento=05` | Tablero completo preagregado: KPIs, series, territorio, demografía y calor; requiere JWT. |
| `GET` | `/api/v1/comparacion/anios?anios=2020,2023&departamento=05` | Compara dos o más años (2020–2024) alineando las series por mes (Ene–Dic); requiere JWT. |
| `GET` | `/api/v1/comparacion/territorios?departamentos=05,76&anio=acumulado` | Compara departamentos sobre el mismo eje temporal, con opción `incluir_nacional`; requiere JWT. |
| `GET` | `/api/v1/proyecciones?anio=2021&departamento=05&horizonte=365` | Proyección de casos nuevos y activos con escenarios, bandas y backtesting; horizonte 30/60/90/180/365; requiere JWT. |

Ejemplo:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/ingesta \
  -H "Content-Type: application/json" \
  -d '{"chunk_size": 100000, "memory_limit_mb": 1024, "overwrite": true}'

curl http://127.0.0.1:8000/api/v1/ingesta/estado
```

Para cargar la capa Parquet existente en MongoDB y consolidar los agregados del tablero:

```bash
cd backend
python scripts/load_parquet_to_mongo.py --reset
```

El script usa inserción masiva para la carga inicial y reconstruye los
documentos de `kpis_gerenciales` y `dashboard_agregados` desde Parquet. Si los
casos ya están cargados, se pueden recalcular solo los agregados con
`--skip-load`; para actualizar por `id_caso` se usa `--upsert`.

Con el backend en ejecución, se puede medir el percentil 95 de los endpoints:

```bash
python scripts/benchmark_kpis.py --requests 100
python scripts/benchmark_dashboard.py --requests 100
python scripts/benchmark_proyecciones.py --requests 100
```

La documentación interactiva está en `http://127.0.0.1:8000/docs`.

## Frontend

El frontend React incluye la landing, las ventanas de login y registro, y el
dashboard protegido. El login y el registro devuelven un JWT que se guarda en
`localStorage`; al autenticarse se redirige automáticamente a `/dashboard`.

```bash
cd frontend
npm ci                      # instala dependencias en node_modules/
cp .env.example .env        # opcional: ajustar VITE_API_URL
npm run dev
```

`npm ci` respeta `package-lock.json`; use `npm install` solo si necesita
actualizar dependencias. Otros comandos disponibles:

```bash
npm run build               # genera la carpeta dist/
npm run preview             # sirve la build localmente
npm run lint                # oxlint
```

Por defecto el frontend consume `http://127.0.0.1:8000/api/v1`. El backend debe
estar en ejecución y MongoDB disponible para registrar o autenticar usuarios.
Los usuarios de prueba se crean con:

```bash
cd backend
python scripts/create_user.py --seed
```

Rutas del frontend: `/` (landing), `/login`, `/register` y `/dashboard`
(protegida: sin sesión redirige a `/login`).

El tablero consume `/api/v1/dashboard`. Los KPIs, la tendencia, la
distribución territorial, el sexo, la edad y el mapa de calor usan datos
reales de MongoDB. La pestaña de comparación consume `/api/v1/comparacion`
(años o territorios), la de proyecciones consume `/api/v1/proyecciones` y la
de informes sigue siendo demostrativa.

## Criterios de aceptación

| Criterio | Implementación |
|---|---|
| Leer el archivo en bloques (ej. 100.000 filas) | `pd.read_csv(..., chunksize=chunk_size)` (o `pd.read_json(..., lines=True, chunksize=...)` para JSON Lines) en `pipeline._iter_chunks`; valor por defecto 100.000. |
| No superar el umbral de RAM | `usecols`, tipos compactos, escritura incremental, dedupe con memoria acotada y `MemoryMonitor` que aborta al superar el límite. Pico medido: 811 MB con límite de 1.024 MB. |
| Normalizar y limpiar el dataset | `cleaner.py`: encabezados a `snake_case`, fechas, DIVIPOLA, edad en años, sexo/categorías y reglas de rechazo. |
| Conservar solo columnas esenciales | 15 columnas finales; el resto se descarta al leer (`usecols`). |
| Cargar sin saturar el servidor | Staging + publicación atómica; filas inválidas separadas en `rechazados/`; manifiesto con métricas. |

## Pruebas

```bash
cd backend
python -m pytest
ruff check app scripts tests
```

Las pruebas cubren normalización, rechazos, deduplicación entre chunks,
particionado, límites de memoria, esquema incompleto, JSON Lines, endpoints
básicos (incluida una ingesta en segundo plano), contrato del tablero y las
definiciones históricas de fallecidos, recuperados y activos.

## Documentación

- [Diccionario de datos](backend/docs/diccionario_datos.md)
- [Arquitectura de la ingesta](backend/docs/arquitectura_ingesta.md)

## Próximos pasos

1. Programar ingestas automáticas y monitoreo.
2. Extender la comparación a nivel de municipios (hoy compara años y departamentos).
3. Incorporar informes PDF y microdatos con sus propios endpoints y
   controles de acceso.
