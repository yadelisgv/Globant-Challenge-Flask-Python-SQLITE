"""Métricas del reto, ahora como JSON y con el año como parámetro."""
from sqlalchemy import and_, case, extract, func, select

from . import db

he, d, j = db.hired_employees, db.departments, db.jobs


def hires_by_quarter(year: int):
    month = extract("month", he.c.hired_at)
    q = lambda lo, hi: func.sum(case((and_(month >= lo, month <= hi), 1), else_=0))
    stmt = (
        select(d.c.department, j.c.job,
               q(1, 3).label("Q1"), q(4, 6).label("Q2"), q(7, 9).label("Q3"), q(10, 12).label("Q4"))
        .select_from(he.join(d, he.c.department_id == d.c.id).join(j, he.c.job_id == j.c.id))
        .where(extract("year", he.c.hired_at) == year)
        .group_by(d.c.department, j.c.job)
        .order_by(d.c.department, j.c.job)
    )
    with db.get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(stmt).mappings()]


def departments_above_mean(year: int):
    counts = (
        select(he.c.department_id, func.count(he.c.id).label("hired"))
        .where(extract("year", he.c.hired_at) == year)
        .group_by(he.c.department_id)
        .subquery()
    )
    mean = select(func.avg(counts.c.hired)).scalar_subquery()
    stmt = (
        select(d.c.id, d.c.department, counts.c.hired)
        .join(counts, d.c.id == counts.c.department_id)
        .where(counts.c.hired > mean)
        .order_by(counts.c.hired.desc())
    )
    with db.get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(stmt).mappings()]
