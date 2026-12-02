from datetime import datetime, timezone
from pydantic import BaseModel, Field, field_validator


class SymptomCreate(BaseModel):
    patient_id: str = Field(..., min_length=1, max_length=100)
    symptom_description: str = Field(..., min_length=1, max_length=500)
    severity: int = Field(..., ge=1, le=10)
    timestamp: datetime | None = None

    @field_validator("patient_id", "symptom_description")
    @classmethod
    def check_not_blank(cls, val):
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("Cannot be blank")
        return cleaned

    @field_validator("timestamp")
    @classmethod
    def to_utc(cls, val):
        if val is None:
            return None
        if val.tzinfo is None:
            return val.replace(tzinfo=timezone.utc)
        return val.astimezone(timezone.utc)


class SymptomResponse(BaseModel):
    id: int
    patient_id: str
    symptom_description: str
    severity: int
    timestamp: str