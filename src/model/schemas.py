"""Pydantic v2 request and response validation schemas.
"""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (BaseModel, ConfigDict, EmailStr, Field, StringConstraints,
                      ValidationError, field_validator)


class _Base(BaseModel):
    # Every string field is stripped of leading/trailing whitespace.
    model_config = ConfigDict(str_strip_whitespace=True)


class RegisterSchema(BaseModel):
    # Not based on _Base: the password must NOT be stripped (spaces are valid
    # password characters and login compares it exactly as typed).
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def _not_blank(cls, value):
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value


class PatientProfileSchema(_Base):
    name: str = Field(min_length=2, max_length=100)
    emergency_contact: str = Field(default="", max_length=255)
    insurance_info: str = Field(default="", max_length=255)


class DoctorProfileSchema(_Base):
    name: str = Field(min_length=2, max_length=100)
    specialty: str = Field(min_length=2, max_length=100)
    alma_mater: str = Field(default="", max_length=150)
    live_status: Literal["Available", "In Consultation", "Offline"]


class ScheduleSchema(_Base):
    # Detailed format checks (HH:MM-HH:MM, day names) live in services.py so the
    working_hours: str = Field(min_length=1, max_length=50)
    break_times: str = Field(default="", max_length=100)
    unavailable_days: str = Field(default="", max_length=100)


class BookingSchema(_Base):
    doctor_id: int = Field(gt=0)
    date_time: datetime
    type: Literal["Consultation", "Follow-up"] = "Consultation"


class ClinicalRecordSchema(_Base):
    diagnosis: str = Field(min_length=1, max_length=255)
    clinical_notes: str = Field(min_length=1)
    prescription_details: str | None = None

    @field_validator("prescription_details")
    @classmethod
    def _blank_means_none(cls, value):
        """An empty prescription box means 'no prescription'."""
        return value or None


class FeedbackSchema(_Base):
    rating: int = Field(ge=1, le=5)
    comments: str | None = Field(default=None, max_length=1000)

    @field_validator("comments")
    @classmethod
    def _blank_means_none(cls, value):
        return value or None


ROLE_CHOICES = Literal["patient", "doctor", "front_desk", "admin"]

class AdminCreateUserSchema(BaseModel):
    # Not based on _Base: the password must not be stripped.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: ROLE_CHOICES
    specialty: str | None = Field(default=None, max_length=100)

    @field_validator("password")
    @classmethod
    def _not_blank(cls, value):
        if not value.strip():
            raise ValueError("Password cannot be blank.")
        return value

    @field_validator("specialty")
    @classmethod
    def _blank_specialty_is_none(cls, value):
        return (value or "").strip() or None


class AdminUpdateUserSchema(_Base):
    role: ROLE_CHOICES
    status: Literal["active", "deactivated"]


class AdminScheduleOverrideSchema(ScheduleSchema):
    # Same fields and format rules as a doctor's own schedule + which doctor.
    doctor_id: int = Field(gt=0)




def first_error_message(exc: ValidationError) -> str:
    """Turn the first Pydantic error into a short, human-readable sentence."""
    err = exc.errors()[0]
    loc = err.get("loc") or ()
    field = str(loc[-1]).replace("_", " ").capitalize() if loc else "Input"
    kind = err.get("type", "")
    ctx = err.get("ctx") or {}

    if kind == "missing":
        msg = "This field is required."
    elif kind == "string_too_short":
        msg = f"Must be at least {ctx.get('min_length', 1)} character(s) long."
    elif kind == "string_too_long":
        msg = f"Must be at most {ctx.get('max_length', '')} characters long."
    elif kind == "literal_error":
        msg = "Please choose one of the listed options."
    elif kind.startswith("datetime"):
        msg = "Please enter a valid date and time."
    elif kind in ("int_parsing", "int_type", "greater_than"):
        msg = "Please choose a valid option."
    elif "email" in err.get("msg", "").lower():
        msg = "Please enter a valid email address."
    elif kind == "greater_than_equal":
        msg = f"Must be at least {ctx.get('ge')}."
    elif kind == "less_than_equal":
        msg = f"Must be at most {ctx.get('le')}."
    else:
        msg = err.get("msg", "Invalid value.")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
    return f"{field}: {msg}"


def error_message(exc: Exception) -> str:
    """Single helper for controllers: works for ValidationError and ValueError."""
    if isinstance(exc, ValidationError):
        return first_error_message(exc)
    return str(exc)

def _check_dates(value):
    if not [part for part in value.split(",") if part.strip()]:
        raise ValueError("Please enter at least one appointment date.")
    return value


class CreateCarePlanSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    doctor_id: int
    title: str = Field(min_length=3, max_length=150)
    appointment_dates: str
    notes: str | None = None

    @field_validator("appointment_dates")
    @classmethod
    def at_least_one_date(cls, value):
        return _check_dates(value)


class UpdateCarePlanSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=150)
    appointment_dates: str
    notes: str | None = None

    @field_validator("appointment_dates")
    @classmethod
    def at_least_one_date(cls, value):
        return _check_dates(value)

