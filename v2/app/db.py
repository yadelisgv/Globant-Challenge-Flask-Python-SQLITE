"""Esquema de base de datos. Corrige P1: ahora hay PK y FK."""
from sqlalchemy import (Column, DateTime, ForeignKey, Integer, MetaData, String, Table,
                        Text, create_engine, func)

from . import config

metadata = MetaData()

departments = Table(
    "departments", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("department", String(255), nullable=False),
    Column("loaded_at", DateTime, nullable=False, server_default=func.now()),
)

jobs = Table(
    "jobs", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("job", String(255), nullable=False),
    Column("loaded_at", DateTime, nullable=False, server_default=func.now()),
)

hired_employees = Table(
    "hired_employees", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("name", String(255), nullable=False),
    Column("hired_at", DateTime, nullable=False, index=True),
    Column("department_id", Integer, ForeignKey("departments.id"), nullable=False, index=True),
    Column("job_id", Integer, ForeignKey("jobs.id"), nullable=False, index=True),
    Column("loaded_at", DateTime, nullable=False, server_default=func.now()),
)

ingestion_jobs = Table(
    "ingestion_jobs", metadata,
    Column("job_id", String(36), primary_key=True),
    Column("table_name", String(50), nullable=False),
    Column("file_uri", Text, nullable=False),
    Column("status", String(20), nullable=False),  # queued | running | done | failed
    Column("rows_ok", Integer, nullable=False, default=0),
    Column("rows_rejected", Integer, nullable=False, default=0),
    Column("error", Text),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("finished_at", DateTime),
)

# Corrige P2: las filas inválidas ya no desaparecen, quedan en cuarentena con su motivo.
rejected_rows = Table(
    "rejected_rows", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("job_id", String(36), nullable=True),  # NULL si vino por la API de lotes
    Column("table_name", String(50), nullable=False),
    Column("row_number", Integer),
    Column("raw", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("rejected_at", DateTime, nullable=False, server_default=func.now()),
)

TABLES = {"departments": departments, "jobs": jobs, "hired_employees": hired_employees}

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(config.DATABASE_URL, future=True)
        metadata.create_all(_engine)
    return _engine


def reset_engine():
    """Solo para tests: fuerza a crear un engine nuevo con la configuración actual."""
    global _engine
    _engine = None
