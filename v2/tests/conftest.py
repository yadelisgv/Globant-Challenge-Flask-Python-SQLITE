import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]  # raíz del repo (donde está files_csv/)
CSV_DIR = ROOT / "files_csv"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app import config, db
    # En CI se usa PostgreSQL (TEST_DATABASE_URL); en local, SQLite temporal.
    url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(config, "DATABASE_URL", url)
    monkeypatch.setattr(config, "RAW_STORAGE_DIR", str(tmp_path / "raw"))
    monkeypatch.setattr(config, "REDIS_URL", None)
    monkeypatch.setattr(config, "API_KEY", "test-key")
    db.reset_engine()
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    c.headers.update({"X-API-Key": "test-key"})
    yield c
    db.metadata.drop_all(db.get_engine())
    db.reset_engine()


def upload(client, table):
    data = (CSV_DIR / f"{table}.csv").read_bytes()
    r = client.post("/v1/uploads", params={"table": table},
                    files={"file": (f"{table}.csv", data, "text/csv")})
    assert r.status_code == 202, r.text
    job = client.get(r.json()["status_url"]).json()
    assert job["status"] == "done", job
    return job
