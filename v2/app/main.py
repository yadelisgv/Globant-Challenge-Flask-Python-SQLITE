"""API v2: ingesta y métricas en JSON, con API key y cargas asíncronas."""
import logging
import uuid
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from sqlalchemy import select

from . import config, db, ingestion, metrics, storage
from .schemas import BatchRequest, BatchResponse, Rejected, UploadAccepted

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

TableName = Literal["departments", "jobs", "hired_employees"]

app = FastAPI(title="Globant Data Engineering Challenge · v2", version="2.0.0")


def require_api_key(x_api_key: str = Header(default="")):
    if x_api_key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/v1/{table}/batch", response_model=BatchResponse, dependencies=[Depends(require_api_key)])
def insert_batch(table: TableName, body: BatchRequest):
    """Inserta de 1 a 1000 filas en una sola petición (síncrono)."""
    rows = list(enumerate(body.rows, start=1))
    n_ok, rejected = ingestion.load_rows(table, rows)
    return BatchResponse(table=table, inserted_or_updated=n_ok,
                         rejected=[Rejected(row_number=n, reason=r) for n, _, r in rejected])


@app.post("/v1/uploads", status_code=202, response_model=UploadAccepted,
          dependencies=[Depends(require_api_key)])
async def upload_csv(background: BackgroundTasks, table: TableName = Query(...),
                     file: UploadFile = File(...)):
    """Guarda el CSV original y encola su carga. La tabla se indica explícitamente (P4)."""
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    uri = storage.save_raw(table, data)
    job_id = str(uuid.uuid4())
    ingestion.create_job(table, uri, job_id)
    if config.REDIS_URL:
        from redis import Redis
        from rq import Queue
        Queue("ingestion", connection=Redis.from_url(config.REDIS_URL)).enqueue(
            "app.ingestion.process_upload", job_id)
    else:
        background.add_task(ingestion.process_upload, job_id)
    return UploadAccepted(job_id=job_id, status="queued", status_url=f"/v1/jobs/{job_id}")


@app.get("/v1/jobs/{job_id}", dependencies=[Depends(require_api_key)])
def job_status(job_id: str):
    t = db.ingestion_jobs
    with db.get_engine().connect() as conn:
        row = conn.execute(select(t).where(t.c.job_id == job_id)).mappings().first()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        rej = db.rejected_rows
        sample = conn.execute(select(rej.c.row_number, rej.c.reason)
                              .where(rej.c.job_id == job_id).limit(20)).mappings().all()
    return {**dict(row), "rejected_sample": [dict(r) for r in sample]}


@app.get("/v1/metrics/hires-by-quarter", dependencies=[Depends(require_api_key)])
def hires_by_quarter(year: int = 2021):
    return metrics.hires_by_quarter(year)


@app.get("/v1/metrics/departments-above-mean", dependencies=[Depends(require_api_key)])
def departments_above_mean(year: int = 2021):
    return metrics.departments_above_mean(year)
