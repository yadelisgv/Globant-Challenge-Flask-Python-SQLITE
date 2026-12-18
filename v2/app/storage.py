"""Almacén del fichero original (raw). En local es una carpeta; en cloud sería S3/GCS.
Guardar el original hace la carga auditable y permite reprocesarla."""
import os
import uuid
from datetime import datetime, timezone

from . import config


def save_raw(table: str, data: bytes) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = os.path.join(config.RAW_STORAGE_DIR, table)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{ts}_{uuid.uuid4().hex}.csv")
    with open(path, "wb") as f:
        f.write(data)
    return path


def read_raw(uri: str) -> bytes:
    with open(uri, "rb") as f:
        return f.read()
