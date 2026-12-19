import csv
import io
import secrets
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.model.database import db
from src.model.models import (Appointment, AuditLog, BillingStatement, Doctor,
                          DoctorSchedule, Feedback, MedicalRecord, Patient,
                          Prescription, User,CarePlan)
from src.model.repositories import (appointment_repository, audit_repository,
                                    care_plan_repository, doctor_repository,
                                    medical_repository, patient_repository,
                                    user_repository)


# Clinic-wide rules (Design Doc Appendix B, item 2: slot length & pricing).

SLOT_MINUTES = 30                  # every appointment lasts one 30-minute slot
APPOINTMENT_TYPES = ("Consultation", "Follow-up")
FOLLOW_UP_RATE = 0.6               # follow-ups cost 60% of the consultation fee
LIVE_STATUSES = ("Available", "In Consultation", "Offline")
ACTIVE_STATUSES = ("pending", "accepted")   # statuses that occupy a time slot
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday",
             "Friday", "Saturday", "Sunday")

AUDIT_ACTIONS = ("VIEW", "CREATE", "MODIFY", "EXPORT")
ROLES = ("patient", "doctor", "front_desk", "admin")
USER_STATUSES = ("active", "deactivated")
DEFAULT_SPECIALTY = "General Practice"


# Strategy pattern: how much each appointment type costs.

class PricingStrategy:
    """Base class: turns a doctor's consultation fee into the price of one appointment."""

    def calculate(self, fee):
        raise NotImplementedError


class ConsultationPricing(PricingStrategy):
    rate = 1.0

    def calculate(self, fee):
        return round(fee * self.rate, 2)


class FollowUpPricing(PricingStrategy):
    rate = FOLLOW_UP_RATE

    def calculate(self, fee):
        return round(fee * self.rate, 2)


PRICING_STRATEGIES = {
    "Consultation": ConsultationPricing(),
    "Follow-up": FollowUpPricing(),
}



# Small internal helpers

def _commit():
    """Commit, turning any database failure into a safe, friendly error."""
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise ValueError("We could not save your changes. Please try again.")


def _parse_time(text):
    try:
        return datetime.strptime(text.strip(), "%H:%M").time()
    except ValueError:
        raise ValueError(f"'{text.strip()}' is not a valid time. Use 24-hour HH:MM, e.g. 09:00.")


def _parse_range(text):
    """'09:00-17:00' -> (time(9,0), time(17,0))."""
    parts = text.split("-")
    if len(parts) != 2:
        raise ValueError(f"'{text.strip()}' is not a valid time range. Use HH:MM-HH:MM, e.g. 09:00-17:00.")
    start, end = _parse_time(parts[0]), _parse_time(parts[1])
    if start >= end:
        raise ValueError(f"In '{text.strip()}' the start time must be before the end time.")
    return start, end


def _parse_ranges(text):
    """'10:00-10:15, 13:00-14:00' -> list of (start, end). Empty text -> []."""
    text = (text or "").strip()
    if not text:
        return []
    return [_parse_range(chunk) for chunk in text.split(",") if chunk.strip()]


def _parse_days(text):
    """'friday, Saturday' -> ['Friday', 'Saturday'] (validated, normalised)."""
    days = []
    for chunk in (text or "").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = next((d for d in DAY_NAMES if d.lower() == chunk.lower()), None)
        if match is None:
            raise ValueError(f"'{chunk}' is not a day of the week. Use names such as Friday,Saturday.")
        if match not in days:
            days.append(match)
    return days


def _required(value, label):
    value = (value or "").strip()
    if not value:
        raise ValueError(f"{label} is required.")
    return value


def _get_doctor(doctor_id, lock=False):
    # lock=True: bookings for the same doctor at the same moment are processed
    # one after the other, so the conflict check below cannot be raced.
    doctor = doctor_repository.get_by_id(doctor_id, lock=lock)
    if doctor is None:
        raise ValueError("That doctor could not be found.")
    return doctor


def _get_patient(patient_id):
    patient = patient_repository.get_by_id(patient_id)
    if patient is None:
        raise ValueError("That patient could not be found.")
    return patient


def _get_appointment(appointment_id):
    appt = appointment_repository.get_by_id(appointment_id)
    if appt is None:
        raise ValueError("That appointment could not be found.")
    return appt


def _check_type(appt_type):
    if appt_type not in APPOINTMENT_TYPES:
        raise ValueError("Please choose Consultation or Follow-up as the appointment type.")


def _validate_slot(doctor, date_time, exclude_appointment_id=None):
    """Check every scheduling rule; return the cleaned date_time or raise ValueError."""
    if date_time.tzinfo is not None:
        date_time = date_time.replace(tzinfo=None)
    date_time = date_time.replace(second=0, microsecond=0)

    if date_time <= datetime.now():
        raise ValueError("Please choose a date and time in the future.")
    if date_time.minute % SLOT_MINUTES != 0:
        raise ValueError("Appointments start on the hour or half hour, for example 09:00 or 09:30.")

    schedule = doctor.schedule
    if schedule is None or not (schedule.working_hours or "").strip():
        raise ValueError(f"{doctor.name} has not published working hours yet.")

    # 1. Unavailable day
    day_name = DAY_NAMES[date_time.weekday()]
    if day_name in _parse_days(schedule.unavailable_days):
        raise ValueError(f"{doctor.name} is not available on {day_name}s. Please choose another day.")

    # 2. Working hours (the whole slot must fit inside)
    open_t, close_t = _parse_range(schedule.working_hours)
    slot_end = date_time + timedelta(minutes=SLOT_MINUTES)
    if slot_end.date() != date_time.date() or not (open_t <= date_time.time() and slot_end.time() <= close_t):
        raise ValueError(
            f"{doctor.name} works {open_t.strftime('%H:%M')}-{close_t.strftime('%H:%M')}. "
            "Please choose a time within those hours.")

    # 3. Break times
    for b_start, b_end in _parse_ranges(schedule.break_times):
        if date_time.time() < b_end and slot_end.time() > b_start:
            raise ValueError(
                f"{doctor.name} is on a break from {b_start.strftime('%H:%M')} to "
                f"{b_end.strftime('%H:%M')}. Please choose another time.")

    # 4. Double-booking
    clash = appointment_repository.find_clash(
        doctor.doctor_id, date_time, ACTIVE_STATUSES,
        exclude_appointment_id=exclude_appointment_id)
    if clash is not None:
        raise ValueError("That time slot has just been taken. Please choose another time.")

    return date_time



# FR-01 / FR-02: registration, login, patient profile

def register_patient(name, email, password) -> User:
    name = _required(name, "Name")
    email = _required(email, "Email").lower()
    if len(password or "") < 8 or not (password or "").strip():
        raise ValueError("Password must be at least 8 characters long.")
    if user_repository.get_by_email(email) is not None:
        raise ValueError("An account with this email already exists. Please sign in instead.")

    user = User(email=email, role="patient", status="active")
    user.set_password(password)
    try:
        user_repository.add(user)  # flushes: get user.user_id for the Patient row
        patient_repository.add(Patient(patient_id=user.user_id, name=name,
                                       emergency_contact="", insurance_info=""))
        _commit()
    except IntegrityError:  # two people registering the same email at once
        db.session.rollback()
        raise ValueError("An account with this email already exists. Please sign in instead.")
    except SQLAlchemyError:
        db.session.rollback()
        raise ValueError("We could not create your account. Please try again.")
    return user


def authenticate_user(email, password) -> User | None:
    """Return the User if credentials are right and the account is active.
    A deactivated account raises ValueError (only after the password is correct,
    so the message does not reveal which emails exist)."""
    user = user_repository.get_by_email((email or "").strip().lower())
    if user is None or not user.check_password(password or ""):
        return None
    if user.status != "active":
        raise ValueError("Account is deactivated. Contact clinic admin.")
    return user


def get_user(user_id) -> User | None:
    """Used by the access decorators to re-check status/role on each request."""
    return user_repository.get_by_id(user_id) if user_id else None


def update_patient_profile(patient_id, name, emergency_contact, insurance_info) -> Patient:
    patient = _get_patient(patient_id)  
    patient.name = _required(name, "Name")
    patient.emergency_contact = (emergency_contact or "").strip()
    patient.insurance_info = (insurance_info or "").strip()
    _commit()
    return patient


def get_patient_dashboard_data(patient_id) -> dict:
    patient = _get_patient(patient_id)
    appointments = appointment_repository.list_for_patient(patient_id)
    records = medical_repository.list_records_for_patient(patient_id)
    prescriptions = medical_repository.list_prescriptions_for_patient(patient_id)
    bills = appointment_repository.list_bills_for_patient(patient_id)
    return {"patient": patient, "appointments": appointments, "records": records,
            "prescriptions": prescriptions, "bills": bills,"care_plans": get_patient_care_plans(patient_id),
        "doctors": search_doctors(),}

# FR-17: billing statement history

def get_patient_billing_detail(bill_id: int, patient_id: int) -> BillingStatement:
    bill = appointment_repository.get_bill(bill_id)
    if bill is None or bill.patient_id != patient_id:
        raise ValueError("Billing statement not found.")
    return bill

# FR-18: patient appointment feedback

def submit_appointment_feedback(
    appointment_id: int,
    patient_id: int,
    rating: int,
    comments: str | None = None,
) -> Feedback:
    appt = appointment_repository.get_by_id(appointment_id)
    if appt is None or appt.patient_id != patient_id:
        raise ValueError("Appointment not found.")
    if appt.status != "completed":
        raise ValueError("Feedback can only be submitted after an appointment is completed.")
    if appointment_repository.get_feedback(appointment_id) is not None:
        raise ValueError("You have already submitted feedback for this appointment.")

    cleaned_comments = comments.strip() if comments and comments.strip() else None
    feedback = Feedback(
        patient_id=patient_id,
        doctor_id=appt.doctor_id,
        appointment_id=appointment_id,
        rating=rating,
        comments=cleaned_comments,
    )
    appointment_repository.add_feedback(feedback)
    _commit()
    return feedback

# FR-04 / FR-05 / FR-21: search, booking, billing estimate

def get_doctor(doctor_id) -> Doctor:
    """Small helper so controllers never need to query the database."""
    return _get_doctor(doctor_id)


def search_doctors(specialty=None, query=None) -> list[Doctor]:
    """Filter by specialty and/or a free-text search on name or specialty."""
    specialty = (specialty or "").strip() or None
    query = (query or "").strip() or None
    return doctor_repository.search(specialty=specialty, query=query)


def get_billing_estimate(doctor_id, appt_type) -> float:
    _check_type(appt_type)
    doctor = _get_doctor(doctor_id)
    strategy = PRICING_STRATEGIES.get(appt_type, PRICING_STRATEGIES["Consultation"])
    return strategy.calculate(doctor.consultation_fee)


def book_appointment(patient_id, doctor_id, date_time, appt_type) -> Appointment:
    _check_type(appt_type)
    _get_patient(patient_id)
    doctor = _get_doctor(doctor_id, lock=True)
    date_time = _validate_slot(doctor, date_time)

    appt = Appointment(patient_id=patient_id, doctor_id=doctor_id,
                       date_time=date_time, type=appt_type, status="pending")
    amount = get_billing_estimate(doctor_id, appt_type)
    itemized_details = f"{appt_type} with Dr. {doctor.name} ({doctor.specialty}): ${amount:.2f}"
    appointment_repository.add_bill(BillingStatement(
        patient_id=patient_id,
        appointment_id=appt.appointment_id,
        date=datetime.now(),
        amount=amount,
        status="Estimated",
        details=itemized_details,
    ))
    appointment_repository.add(appt)  # flushes: get appointment_id for the bill
    appointment_repository.add_bill(BillingStatement(
        patient_id=patient_id, appointment_id=appt.appointment_id,
        date=datetime.now(), amount=get_billing_estimate(doctor_id, appt_type),
        status="Estimated"))
    _commit()
    return appt


def reschedule_appointment(appointment_id, patient_id, new_date_time) -> Appointment:
    appt = _get_appointment(appointment_id)
    if appt.patient_id != patient_id:
        raise ValueError("That appointment could not be found.")
    if appt.status not in ACTIVE_STATUSES:
        raise ValueError(f"A {appt.status} appointment cannot be rescheduled.")

    doctor = _get_doctor(appt.doctor_id, lock=True)
    appt.date_time = _validate_slot(doctor, new_date_time,
                                    exclude_appointment_id=appt.appointment_id)
    appt.status = "pending"  # the doctor must approve the new time
    _commit()
    return appt


def cancel_appointment(appointment_id, user_id, role) -> Appointment:
    appt = _get_appointment(appointment_id)

    allowed = (
        (role == "patient" and appt.patient_id == user_id)
        or (role == "doctor" and appt.doctor_id == user_id)
        or role in ("front_desk", "admin")
    )
    if not allowed:
        raise ValueError("You are not allowed to cancel this appointment.")
    if appt.status not in ACTIVE_STATUSES:
        raise ValueError(f"A {appt.status} appointment cannot be cancelled.")

    appt.status = "cancelled"
    for bill in appt.bills:
        if bill.status == "Estimated":
            bill.status = "Cancelled"
    _commit()
    return appt



# FR-07 / FR-08 / FR-22 / FR-23: doctor workspace

def review_appointment_request(appointment_id, doctor_id, decision) -> Appointment:
    decision = (decision or "").strip().lower()
    if decision not in ("accepted", "declined"):
        raise ValueError("Decision must be 'accepted' or 'declined'.")
    appt = _get_appointment(appointment_id)
    if appt.doctor_id != doctor_id:
        raise ValueError("That appointment request could not be found.")
    if appt.status != "pending":
        raise ValueError(f"This request has already been handled (status: {appt.status}).")

    appt.status = decision
    if decision == "declined":
        for bill in appt.bills:
            if bill.status == "Estimated":
                bill.status = "Cancelled"
    _commit()
    return appt


def get_doctor_workspace_data(doctor_id) -> dict:
    doctor = _get_doctor(doctor_id)
    appointments = appointment_repository.list_for_doctor(doctor_id, "accepted")
    pending = appointment_repository.list_for_doctor(doctor_id, "pending")
    return {"doctor": doctor, "schedule": doctor.schedule,
            "appointments": appointments, "pending_requests": pending,"care_plans": get_doctor_care_plans(doctor_id),}


def update_doctor_schedule(doctor_id, working_hours, break_times, unavailable_days) -> DoctorSchedule:
    doctor = _get_doctor(doctor_id)
    working_hours = _required(working_hours, "Working hours")
    open_t, close_t = _parse_range(working_hours)

    breaks = _parse_ranges(break_times)
    for b_start, b_end in breaks:
        if b_start < open_t or b_end > close_t:
            raise ValueError("Break times must fall inside your working hours.")
    days = _parse_days(unavailable_days)

    #store a tidy, normalised version of what was typed.
    fmt = lambda t: t.strftime("%H:%M")
    schedule = doctor.schedule
    if schedule is None:
        schedule = DoctorSchedule(doctor_id=doctor_id)
        doctor_repository.add_schedule(schedule)
    schedule.working_hours = f"{fmt(open_t)}-{fmt(close_t)}"
    schedule.break_times = ",".join(f"{fmt(s)}-{fmt(e)}" for s, e in breaks)
    schedule.unavailable_days = ",".join(days)
    _commit()
    return schedule


def update_doctor_profile(doctor_id, name, specialty, alma_mater, live_status) -> Doctor:
    doctor = _get_doctor(doctor_id)
    if live_status not in LIVE_STATUSES:
        raise ValueError("Live status must be Available, In Consultation or Offline.")
    doctor.name = _required(name, "Name")
    doctor.specialty = _required(specialty, "Specialty")
    doctor.alma_mater = (alma_mater or "").strip()
    doctor.live_status = live_status
    _commit()
    return doctor



# FR-03 / FR-09 / FR-10 / FR-11: charts, diagnoses, prescriptions

def get_patient_chart(patient_id) -> dict:
    patient = _get_patient(patient_id)
    records = medical_repository.list_records_for_patient(patient_id)
    prescriptions = medical_repository.list_prescriptions_for_patient(patient_id)
    return {"patient": patient, "records": records, "prescriptions": prescriptions}


def get_appointment_for_doctor(appointment_id, doctor_id) -> Appointment:
    """Load an appointment, making sure it belongs to this doctor."""
    appt = _get_appointment(appointment_id)
    if appt.doctor_id != doctor_id:
        raise ValueError("That appointment could not be found.")
    return appt


def save_clinical_record(appointment_id, doctor_id, diagnosis, clinical_notes,
                         prescription_details=None) -> MedicalRecord:
    appt = get_appointment_for_doctor(appointment_id, doctor_id)
    if appt.status == "completed":
        raise ValueError("This appointment already has a clinical record.")
    if appt.status != "accepted":
        raise ValueError("Only accepted appointments can be documented. Please accept the request first.")

    record = MedicalRecord(
        patient_id=appt.patient_id, doctor_id=doctor_id,
        appointment_id=appt.appointment_id,
        diagnosis=_required(diagnosis, "Diagnosis"),
        clinical_notes=_required(clinical_notes, "Clinical notes"),
        created_at=datetime.now())
    medical_repository.add_record(record)  # flushes: get record.record_id

    if prescription_details and prescription_details.strip():
        medical_repository.add_prescription(Prescription(
            record_id=record.record_id, patient_id=appt.patient_id,
            doctor_id=doctor_id, date_issued=datetime.now(),
            details=prescription_details.strip()))

    appt.status = "completed"
    for bill in appt.bills:
        if bill.status == "Estimated":
            bill.status = "Issued"
    _commit()
    return record



# FR-16: front desk booking for walk-in patients

def frontdesk_book_appointment(patient_email, patient_name, doctor_id, date_time, appt_type) -> tuple[Appointment, str | None]:
    email = _required(patient_email, "Patient email").lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Please enter a valid patient email address.")

    temp_password = None
    try:
        user = user_repository.get_by_email(email)
        if user is not None:
            if user.role != "patient" or user.patient is None:
                raise ValueError("That email belongs to a staff account, not a patient.")
            patient_id = user.user_id
        else:
            name = _required(patient_name, "Patient name")
            temp_password = secrets.token_urlsafe(12)
            user = User(email=email, role="patient", status="active")
            user.set_password(temp_password)
            user_repository.add(user)
            patient_repository.add(Patient(patient_id=user.user_id, name=name,
                                           emergency_contact="", insurance_info=""))
            patient_id = user.user_id

        appt = book_appointment(patient_id, doctor_id, date_time, appt_type)
        return appt, temp_password
    except IntegrityError:
        db.session.rollback()
        raise ValueError("That email was just registered. Please submit the booking again.")
    except Exception:
        db.session.rollback()
        raise
def _clean_dates(text):
    return ", ".join(part.strip() for part in text.split(",") if part.strip())


def create_care_plan(patient_id, doctor_id, title, appointment_dates, notes=None):
    if doctor_repository.get_by_id(doctor_id) is None:
        raise ValueError("Selected doctor not found.")
    dates = _clean_dates(appointment_dates)
    if not dates:
        raise ValueError("Please enter at least one appointment date.")

    plan = CarePlan(patient_id=patient_id, doctor_id=doctor_id, title=title.strip(),
                    appointment_dates=dates, notes=notes.strip() if notes else None,
                    status="pending")
    care_plan_repository.add(plan)
    _commit()
    return plan


def get_patient_care_plans(patient_id):
    return care_plan_repository.list_for_patient(patient_id)


def get_doctor_care_plans(doctor_id):
    return care_plan_repository.list_for_doctor(doctor_id)


def _get_own_plan(plan_id, doctor_id):
    plan = care_plan_repository.get_by_id(plan_id)
    if plan is None or plan.doctor_id != doctor_id:
        raise ValueError("Unauthorized or plan not found.")
    return plan


def doctor_update_care_plan(plan_id, doctor_id, title, appointment_dates, notes=None):
    plan = _get_own_plan(plan_id, doctor_id)
    dates = _clean_dates(appointment_dates)
    if not dates:
        raise ValueError("Please enter at least one appointment date.")
    plan.title = title.strip()
    plan.appointment_dates = dates
    plan.notes = notes.strip() if notes else None
    plan.status = "edited"
    _commit()
    return plan


def doctor_reject_care_plan(plan_id, doctor_id, reason=None):
    plan = _get_own_plan(plan_id, doctor_id)
    plan.status = "rejected"
    if reason and reason.strip():
        plan.notes = (plan.notes or "") + f"\n[Rejected]: {reason.strip()}"
    _commit()
    return plan


# FR-13: audit logs

def log_audit_event(user_id: int, action: str, record_type: str,
                    record_id: int | None = None) -> None:
    audit_repository.add(AuditLog(user_id=user_id, action=action, record_type=record_type,
                                  record_id=record_id, timestamp=datetime.now()))
    _commit()


def get_audit_logs(action_filter: str | None = None) -> list[AuditLog]:
    """Newest first. An unknown/empty filter means 'All'. Capped at 200 rows."""
    action = action_filter if action_filter in AUDIT_ACTIONS else None
    return audit_repository.list_recent(action)


def _csv_safe(value) -> str:
    """Stop spreadsheet formula injection from free-text clinical notes."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_patient_records_csv(patient_id: int, actor_user_id: int) -> str:
    chart = get_patient_chart(patient_id)  # raises ValueError if patient is unknown
    patient = chart["patient"]

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Patient", "Entry Type", "Date", "Doctor", "Diagnosis", "Notes / Details"])
    for rec in chart["records"]:
        writer.writerow([_csv_safe(patient.name), "Medical record",
                         rec.created_at.strftime("%Y-%m-%d %H:%M"),
                         _csv_safe(rec.doctor.name), _csv_safe(rec.diagnosis),
                         _csv_safe(rec.clinical_notes)])
    for rx in chart["prescriptions"]:
        writer.writerow([_csv_safe(patient.name), "Prescription",
                         rx.date_issued.strftime("%Y-%m-%d %H:%M"),
                         _csv_safe(rx.doctor.name), "", _csv_safe(rx.details)])

    log_audit_event(actor_user_id, "EXPORT", "MedicalRecord", patient_id)
    return buffer.getvalue()


# FR-14: admin user & role management

def get_all_users() -> list[User]:
    return user_repository.list_all()


def _add_profile(user, role, name, specialty=None):
    """Create the Patient / Doctor (+ default schedule) row for this role if missing."""
    if role == "patient" and patient_repository.get_by_id(user.user_id) is None:
        patient_repository.add(Patient(patient_id=user.user_id, name=name,
                                       emergency_contact="", insurance_info=""))
    elif role == "doctor":
        if doctor_repository.get_by_id(user.user_id) is None:
            doctor_repository.add(Doctor(doctor_id=user.user_id, name=name,
                                         specialty=specialty or DEFAULT_SPECIALTY,
                                         alma_mater="", live_status="Available",
                                         consultation_fee=100.0))
        if doctor_repository.get_schedule(user.user_id) is None:
            doctor_repository.add_schedule(DoctorSchedule(doctor_id=user.user_id,
                                                          working_hours="09:00-17:00",
                                                          break_times="13:00-14:00",
                                                          unavailable_days="Friday"))


def admin_create_user(name, email, password, role, specialty=None) -> User:
    name = _required(name, "Name")
    email = _required(email, "Email").lower()
    if len(password or "") < 8 or not (password or "").strip():
        raise ValueError("Password must be at least 8 characters long.")
    if role not in ROLES:
        raise ValueError("Please choose a valid role.")
    if user_repository.get_by_email(email) is not None:
        raise ValueError("An account with this email already exists.")

    user = User(email=email, role=role, status="active")
    user.set_password(password)
    try:
        user_repository.add(user)  # flushes: get user.user_id for the profile rows
        _add_profile(user, role, name, (specialty or "").strip() or None)
        _commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("An account with this email already exists.")
    except SQLAlchemyError:
        db.session.rollback()
        raise ValueError("We could not create the account. Please try again.")
    return user


def admin_update_user(user_id: int, role: str, status: str, acting_user_id: int) -> User:
    if role not in ROLES:
        raise ValueError("Please choose a valid role.")
    if status not in USER_STATUSES:
        raise ValueError("Status must be active or deactivated.")
    user = user_repository.get_by_id(user_id)
    if user is None:
        raise ValueError("That user could not be found.")
    if user_id == acting_user_id and (status != "active" or role != user.role):
        raise ValueError("You cannot deactivate your own account or change your own role.")

    user.role = role
    user.status = status
    _add_profile(user, role, user.email.split("@")[0])  # basic profile if it is missing
    _commit()
    return user


# FR-15: clinic-wide master schedule

def _conflicting_appointment_ids(appointments) -> set[int]:
    """Ids of appointments that break their doctor's CURRENT schedule or double-book."""
    ids, seen = set(), {}
    for a in appointments:
        key = (a.doctor_id, a.date_time)
        if key in seen:
            ids.update((a.appointment_id, seen[key]))
        seen[key] = a.appointment_id

        sched = a.doctor.schedule
        if sched is None or not (sched.working_hours or "").strip():
            ids.add(a.appointment_id)
            continue
        try:
            end = a.date_time + timedelta(minutes=SLOT_MINUTES)
            open_t, close_t = _parse_range(sched.working_hours)
            outside = (end.date() != a.date_time.date()
                       or not (open_t <= a.date_time.time() and end.time() <= close_t))
            off_day = DAY_NAMES[a.date_time.weekday()] in _parse_days(sched.unavailable_days)
            on_break = any(a.date_time.time() < b_end and end.time() > b_start
                           for b_start, b_end in _parse_ranges(sched.break_times))
        except ValueError:
            continue  # unreadable stored schedule text: do not flag
        if outside or off_day or on_break:
            ids.add(a.appointment_id)
    return ids


def get_master_schedule_data() -> dict:
    doctors = doctor_repository.search()  # no filters: every doctor, ordered by name
    appointments = appointment_repository.list_from(ACTIVE_STATUSES, datetime.now())
    return {"doctors": doctors, "appointments": appointments,
            "conflicts": _conflicting_appointment_ids(appointments)}


def admin_override_schedule(doctor_id: int, working_hours: str, break_times: str,
                            unavailable_days: str) -> DoctorSchedule:
    # Same validation and create-or-update behaviour as the doctor's own form.
    return update_doctor_schedule(doctor_id, working_hours, break_times, unavailable_days)


def admin_cancel_conflicting_appointment(appointment_id: int) -> Appointment:
    # Reuses cancel_appointment so the estimated bill is cancelled too.
    return cancel_appointment(appointment_id, None, "admin")
