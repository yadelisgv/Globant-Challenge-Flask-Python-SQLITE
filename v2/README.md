# Globant Data Engineering Challenge · v2

Esta es la evolución de la solución original, orientada a producción. La versión original sigue en la raíz del repositorio. El motivo de cada cambio está en [`../EVOLUCION.md`](../EVOLUCION.md).

## Stack
FastAPI · SQLAlchemy · PostgreSQL 16 · Redis + RQ · Pydantic · pytest · GitHub Actions

## Ejecutar con Docker
```bash
cd v2
API_KEY=mi-secreto docker compose up --build
```
- API y Swagger UI: http://localhost:8000/docs
- Todos los endpoints (salvo `/healthz`) requieren la cabecera `X-API-Key: mi-secreto`.

## Ejemplo
```bash
# 1. Subir los CSV (de la carpeta files_csv del repo)
for t in departments jobs hired_employees; do
  curl -s -H "X-API-Key: mi-secreto" -F "file=@../files_csv/$t.csv" \
       "http://localhost:8000/v1/uploads?table=$t"; echo
done

# 2. Consultar el estado de la carga (incluye las filas rechazadas y su motivo)
curl -s -H "X-API-Key: mi-secreto" http://localhost:8000/v1/jobs/<job_id>

# 3. Insertar un lote de 1 a 1000 filas
curl -s -H "X-API-Key: mi-secreto" -H "Content-Type: application/json" \
     -d '{"rows":[{"id":13,"department":"Data"}]}' http://localhost:8000/v1/departments/batch

# 4. Métricas en JSON
curl -s -H "X-API-Key: mi-secreto" "http://localhost:8000/v1/metrics/hires-by-quarter?year=2021"
curl -s -H "X-API-Key: mi-secreto" "http://localhost:8000/v1/metrics/departments-above-mean?year=2021"
```

## Ejecutar en local sin Docker
Si no defines `DATABASE_URL` usa SQLite, y si no defines `REDIS_URL` procesa las cargas en segundo plano dentro de la propia API.
```bash
cd v2
pip install -r requirements-dev.txt
API_KEY=mi-secreto uvicorn app.main:app --reload
```

## Tests
```bash
cd v2
pytest -q                                   # SQLite
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/db pytest -q   # PostgreSQL
```
La CI (`.github/workflows/v2-tests.yml`) ejecuta los tests contra las dos bases de datos.

## Estructura
| Fichero | Responsabilidad |
| --- | --- |
| `app/main.py` | Endpoints HTTP y API key |
| `app/schemas.py` | Validación de filas con Pydantic |
| `app/ingestion.py` | Parseo del CSV, cuarentena de filas inválidas, upsert idempotente en lotes de 1000 |
| `app/metrics.py` | Las dos métricas del reto, portables entre SQLite y PostgreSQL |
| `app/storage.py` | Guardado del fichero original (en cloud sería S3/GCS) |
| `app/worker.py` | Worker RQ que procesa las cargas |
| `app/db.py` | Esquema con PK, FK e índices |
