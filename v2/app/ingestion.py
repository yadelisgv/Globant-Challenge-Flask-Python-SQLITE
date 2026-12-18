"""Lógica de carga: validación, cuarentena y upsert idempotente."""
import csv
import io
import json
import logging
from datetime import datetime, timezone

from pydantic import ValidationError
from sqlalchemy import insert, select, update
from sqlalchemy.dialects import postgresql, sqlite

from . import config, db, storage
from .schemas import COLUMNS, MODELS

log = logging.getLogger("ingestion")


def _upsert_stmt(engine, table):
    """INSERT ... ON CONFLICT (id) DO UPDATE. Corrige P1: reintentar no duplica."""
    dialect = sqlite if engine.dialect.name == "sqlite" else postgresql
    stmt = dialect.insert(table)
    cols = {c.name: stmt.excluded[c.name] for c in table.columns if c.name not in ("id",)}
    return stmt.on_conflict_do_update(index_elements=["id"], set_=cols)


def _fk_sets(conn, table_name):
    if table_name != "hired_employees":
        return None
    return (
        set(conn.execute(select(db.departments.c.id)).scalars()),
        set(conn.execute(select(db.jobs.c.id)).scalars()),
    )


def validate_rows(table_name, raw_rows, fk_sets):
    """Devuelve (filas_validas, rechazos). raw_rows = [(row_number, dict)]."""
    model = MODELS[table_name]
    valid, rejected = [], []
    for row_number, raw in raw_rows:
        clean = {k: (v if v not in ("", None) else None) for k, v in raw.items()}
        try:
            item = model(**{k: v for k, v in clean.items() if v is not None})
        except ValidationError as e:
            reason = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            rejected.append((row_number, raw, reason))
            continue
        if fk_sets:
            dept_ids, job_ids = fk_sets
            if item.department_id not in dept_ids:
                rejected.append((row_number, raw, f"department_id {item.department_id} no existe"))
                continue
            if item.job_id not in job_ids:
                rejected.append((row_number, raw, f"job_id {item.job_id} no existe"))
                continue
        valid.append(item)
    return valid, rejected


def _to_db_row(table_name, item):
    d = item.model_dump()
    if table_name == "hired_employees":
        d["hired_at"] = d.pop("datetime")
    d["loaded_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    return d


def load_rows(table_name, raw_rows, job_id=None):
    """Valida y carga en lotes de 1000; cada lote es una transacción.
    Devuelve (n_ok, rechazos)."""
    engine = db.get_engine()
    table = db.TABLES[table_name]
    stmt = _upsert_stmt(engine, table)
    n_ok, all_rejected = 0, []
    with engine.connect() as conn:
        fk = _fk_sets(conn, table_name)
    for start in range(0, len(raw_rows), config.BATCH_SIZE):
        chunk = raw_rows[start:start + config.BATCH_SIZE]
        valid, rejected = validate_rows(table_name, chunk, fk)
        with engine.begin() as conn:  # transacción por lote
            if valid:
                conn.execute(stmt, [_to_db_row(table_name, v) for v in valid])
            if rejected:
                conn.execute(insert(db.rejected_rows), [
                    {"job_id": job_id, "table_name": table_name, "row_number": n,
                     "raw": json.dumps(raw, default=str, ensure_ascii=False), "reason": r}
                    for n, raw, r in rejected])
        n_ok += len(valid)
        all_rejected += rejected
    log.info("table=%s job_id=%s ok=%d rejected=%d", table_name, job_id, n_ok, len(all_rejected))
    return n_ok, all_rejected


def parse_csv(table_name, data: bytes):
    """CSV sin cabecera, como los del reto. Devuelve [(número_de_línea, dict)]."""
    cols = COLUMNS[table_name]
    text = data.decode("utf-8-sig")
    out = []
    for i, values in enumerate(csv.reader(io.StringIO(text)), start=1):
        if not values or all(v.strip() == "" for v in values):
            continue
        values = (values + [""] * len(cols))[:len(cols)]
        out.append((i, dict(zip(cols, values))))
    return out


def create_job(table_name, file_uri, job_id):
    with db.get_engine().begin() as conn:
        conn.execute(insert(db.ingestion_jobs).values(
            job_id=job_id, table_name=table_name, file_uri=file_uri, status="queued",
            rows_ok=0, rows_rejected=0))


def process_upload(job_id: str):
    """Lo ejecuta el worker (o la API en segundo plano si no hay cola)."""
    engine = db.get_engine()
    jobs = db.ingestion_jobs
    with engine.begin() as conn:
        job = conn.execute(select(jobs).where(jobs.c.job_id == job_id)).mappings().one()
        conn.execute(update(jobs).where(jobs.c.job_id == job_id).values(status="running"))
    try:
        rows = parse_csv(job["table_name"], storage.read_raw(job["file_uri"]))
        n_ok, rejected = load_rows(job["table_name"], rows, job_id=job_id)
        values = dict(status="done", rows_ok=n_ok, rows_rejected=len(rejected))
    except Exception as e:  # el job queda marcado como fallido, no se pierde en silencio
        log.exception("job %s failed", job_id)
        values = dict(status="failed", error=str(e))
    with engine.begin() as conn:
        conn.execute(update(jobs).where(jobs.c.job_id == job_id).values(
            finished_at=datetime.now(timezone.utc).replace(tzinfo=None), **values))
