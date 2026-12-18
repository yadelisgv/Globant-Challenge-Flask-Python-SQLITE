"""Validación de filas con Pydantic (antes: dropna() en silencio)."""
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class Department(BaseModel):
    id: int
    department: NonEmpty


class Job(BaseModel):
    id: int
    job: NonEmpty


class HiredEmployee(BaseModel):
    id: int
    name: NonEmpty
    datetime: datetime
    department_id: int
    job_id: int

    @field_validator("datetime")
    @classmethod
    def to_naive_utc(cls, v: datetime) -> datetime:
        if v.tzinfo is not None:
            v = v.astimezone(timezone.utc).replace(tzinfo=None)
        return v


MODELS = {"departments": Department, "jobs": Job, "hired_employees": HiredEmployee}
COLUMNS = {name: list(model.model_fields) for name, model in MODELS.items()}


class BatchRequest(BaseModel):
    # Requisito del reto: de 1 a 1000 filas por petición.
    rows: list[dict] = Field(min_length=1, max_length=1000)


class Rejected(BaseModel):
    row_number: int
    reason: str


class BatchResponse(BaseModel):
    table: str
    inserted_or_updated: int
    rejected: list[Rejected]


class UploadAccepted(BaseModel):
    job_id: str
    status: str
    status_url: str
