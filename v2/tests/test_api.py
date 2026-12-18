from conftest import upload


def test_requires_api_key(client):
    r = client.get("/v1/metrics/hires-by-quarter", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_batch_limits(client):
    assert client.post("/v1/jobs/batch", json={"rows": []}).status_code == 422
    rows = [{"id": i, "job": f"job {i}"} for i in range(1001)]
    assert client.post("/v1/jobs/batch", json={"rows": rows}).status_code == 422
    ok = client.post("/v1/jobs/batch", json={"rows": rows[:1000]})
    assert ok.status_code == 200 and ok.json()["inserted_or_updated"] == 1000


def test_batch_is_idempotent(client):
    rows = [{"id": 1, "department": "Sales"}, {"id": 2, "department": "Legal"}]
    client.post("/v1/departments/batch", json={"rows": rows})
    client.post("/v1/departments/batch", json={"rows": rows})
    from app import db
    from sqlalchemy import func, select
    with db.get_engine().connect() as c:
        assert c.execute(select(func.count()).select_from(db.departments)).scalar() == 2


def test_invalid_rows_are_quarantined_not_lost(client):
    client.post("/v1/departments/batch", json={"rows": [{"id": 1, "department": "Sales"}]})
    client.post("/v1/jobs/batch", json={"rows": [{"id": 1, "job": "Analyst"}]})
    r = client.post("/v1/hired_employees/batch", json={"rows": [
        {"id": 1, "name": "Ana", "datetime": "2021-02-01T10:00:00Z", "department_id": 1, "job_id": 1},
        {"id": 2, "name": "Luis", "datetime": "2021-02-01T10:00:00Z", "department_id": 1},
        {"id": 3, "name": "Eva", "datetime": "2021-02-01T10:00:00Z", "department_id": 99, "job_id": 1},
    ]}).json()
    assert r["inserted_or_updated"] == 1
    reasons = {x["row_number"]: x["reason"] for x in r["rejected"]}
    assert "job_id" in reasons[2] and "department_id 99" in reasons[3]


def test_full_csv_flow_and_metrics(client):
    upload(client, "departments")
    upload(client, "jobs")
    job = upload(client, "hired_employees")
    assert job["rows_ok"] + job["rows_rejected"] == 1999
    assert job["rows_rejected"] > 0  # filas incompletas del CSV de ejemplo, ahora visibles
    again = upload(client, "hired_employees")  # re-subir no duplica
    assert again["rows_ok"] == job["rows_ok"]
    from app import db
    from sqlalchemy import func, select
    with db.get_engine().connect() as c:
        assert c.execute(select(func.count()).select_from(db.hired_employees)).scalar() == job["rows_ok"]

    q = client.get("/v1/metrics/hires-by-quarter", params={"year": 2021}).json()
    assert q and set(q[0]) == {"department", "job", "Q1", "Q2", "Q3", "Q4"}
    above = client.get("/v1/metrics/departments-above-mean", params={"year": 2021}).json()
    assert above and above == sorted(above, key=lambda r: -r["hired"])
