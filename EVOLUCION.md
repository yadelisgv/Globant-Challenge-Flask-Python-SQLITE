# Evolución del proyecto: de v1 a v2

La solución original del reto (**v1**) se conserva intacta en la raíz del repositorio y en el tag `v1.0-original`. La nueva versión (**v2**) está en [`v2/`](v2/). Este documento explica qué estaba mal en v1, cómo se corrigió y por qué.

## 1. Arquitectura v1 (original)

![Arquitectura v1](docs/evolucion/1_globant_v1.png)

Un único proceso Flask en Docker. Un formulario sube el CSV, pandas lo lee, `dropna()` elimina las filas con nulos y `to_sql` lo escribe en trozos de 1000 filas en un fichero SQLite. Las métricas son dos consultas SQL que devuelven HTML.

## 2. Requisitos revisados

**Funcionales**
- Cargar `departments`, `jobs` y `hired_employees` desde CSV a una base de datos SQL.
- Insertar lotes de 1 a 1000 filas en una sola petición.
- Métrica 1: contrataciones por departamento y puesto, por trimestre.
- Métrica 2: departamentos que contrataron por encima de la media.

**No funcionales**
- Integridad: no perder ni duplicar filas; registrar las filas rechazadas con su motivo.
- Idempotencia: reintentar una carga no duplica datos.
- Latencia: métricas en menos de 1 s; un fichero grande no debe bloquear la petición.
- Seguridad: son datos personales, así que hace falta autenticación.
- Auditabilidad: conservar el fichero original.

**Estimación:** unos 50 usuarios internos, pocas cargas al día de ~2.000 filas, menos de 1 RPS y ~7 GB en 10 años. El reto es de calidad del dato, no de escala, por eso la v2 **no** usa microservicios, caché ni Kafka.

## 3. Problemas detectados y cómo se corrigieron

| # | Problema en v1 | Impacto | Corrección en v2 |
| --- | --- | --- | --- |
| P1 | Tablas sin PK ni FK | Subir el mismo CSV dos veces duplicaba todas las filas | PK y FK + `INSERT … ON CONFLICT DO UPDATE` (upsert idempotente) |
| P2 | `dropna()` descartaba filas incompletas sin avisar | 70 de los 1.999 empleados del CSV de ejemplo desaparecían sin dejar rastro | Validación con Pydantic; las filas inválidas van a `rejected_rows` con su motivo y se ven en `GET /v1/jobs/{id}` |
| P3 | SQLite en un fichero dentro del contenedor | Un solo escritor; los datos se perdían al recrear el contenedor | PostgreSQL 16 en su propio servicio (`docker compose`) |
| P4 | La tabla destino se deducía del nombre del fichero | Un fichero mal nombrado fallaba o iba a la tabla equivocada | Parámetro `table` explícito y validado contra una lista permitida |
| P5 | Carga síncrona dentro de la petición HTTP | Timeouts con ficheros grandes | `POST /v1/uploads` → `202 + job_id`; un worker RQ procesa el fichero |
| P6 | Métricas en HTML y con el año fijo en el SQL | No se podían consumir desde otros sistemas | Endpoints JSON con parámetro `year` |
| P7 | Sin autenticación, sin tests, `debug=True` | No apto para producción | API key `X-API-Key`, tests con pytest, CI en SQLite y PostgreSQL, logs, contenedor sin root |
| P8 | Sin comprobación de claves foráneas | Empleados que apuntaban a departamentos inexistentes | Validación contra los ids existentes; esas filas van a cuarentena |

## 4. Arquitectura v2

![Arquitectura v2](docs/evolucion/2_globant_v2.png)

1. El cliente llama a la API con su API key.
2. **Lotes pequeños (≤1000 filas):** se validan y se hace upsert de forma síncrona.
3. **Ficheros CSV:** se guarda el original en el raw storage, se encola un job y la API responde `202` con el `job_id`.
4. El **worker** lee el fichero, lo valida en lotes de 1000 (una transacción por lote), hace upsert de las filas válidas y envía las inválidas a `rejected_rows`.
5. Las métricas leen de PostgreSQL con índices en `hired_at`, `department_id` y `job_id`.

## 5. Decisiones y trade-offs

- **Carga parcial con cuarentena en vez de rechazar el fichero entero:** una fila mala no bloquea las otras 1.929. Si la tasa de error superase un umbral (por ejemplo el 5 %), habría que lanzar una alerta (siguiente paso).
- **SQL y no NoSQL:** los datos son relacionales (empleado → departamento, puesto).
- **Redis + RQ y no Kafka:** son unos pocos jobs al día y basta una cola simple. En cloud sería SQS o Pub/Sub.
- **Mismas métricas, mismos resultados:** con los CSV de ejemplo, la v2 devuelve exactamente lo mismo que la v1 (933 filas departamento-puesto en la métrica 1; los mismos 7 departamentos en la métrica 2).

## 6. Siguientes pasos

- Vistas materializadas para las métricas si crece el volumen.
- Métricas y alertas (Prometheus/Grafana) sobre la tasa de rechazos.
- Raw storage en S3/GCS y despliegue en Cloud Run o ECS detrás de un API Gateway con TLS.
- Para millones de filas al día: carga con Spark a un lakehouse (Delta/Iceberg).

## Diagramas editables
`docs/evolucion/*.drawio` → se abren en [app.diagrams.net](https://app.diagrams.net).
