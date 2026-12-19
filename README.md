# CareClinic - Doctor Appointment & Patient Portal

CSAI 203 (Introduction to Software Engineering), Phase 4 - Zewail City of Science and Technology.

A web portal for a medical clinic. Patients register, manage their profile, search for doctors, request and manage appointments, and see their medical history, prescriptions and billing. Doctors manage their profile and availability, review requests, document visits and review patient care plans. Front desk staff can book on behalf of patients.

## Features

| Area | What it does | Requirement |
|---|---|---|
| Accounts | Patient registration, sign in / sign out, role-based redirect | FR-01 |
| Patient profile | Edit name, emergency contact, insurance information | FR-02 |
| Patient dashboard | Appointments (cancel / reschedule), medical history, prescriptions, billing history | FR-03 |
| Doctor search and booking | Search by name or specialty, book 30-minute slots, conflict checks, fee estimate | FR-04, FR-05, FR-21 |
| Doctor workspace | Accept / decline requests, schedule, live status, profile | FR-07, FR-08, FR-22 |
| Clinical records | Diagnosis, clinical notes and prescriptions for a visit | FR-09, FR-10, FR-11 |
| Front desk | Book appointments for patients | FR-16 |
| Care plans | Patient proposes a plan to a doctor; doctor edits and approves, or rejects | FR-24, FR-25 |

Each team member owns one slice (see *Team workflow*). Not built in this phase: messaging, email reminders, audit logs, admin panel, feedback, session timeout, lab results.

## Tech stack

- Python 3, Flask (Blueprints)
- Flask-SQLAlchemy (SQLite for development)
- Pydantic v2 (+ email-validator) for input validation
- Werkzeug password hashing
- Server-rendered Jinja2 templates, Flask session and flash messages

Intentionally **not** used: application factory, repository pattern, Docker, Celery, JWT, REST JSON APIs, front-end build tools, extra libraries.

## Architecture (MVC)

```
Browser -> Controller (routes) -> Model (services) -> Database
               |
               +--> View (Jinja2 templates) -> HTML page
```

- **View** - `src/view/templates`, `src/view/static`. Only displays data and collects input.
- **Controller** - `src/controller/routes`. Thin handlers: check role, validate with Pydantic, call a service, flash and redirect.
- **Model** - `src/model`. Models, schemas and services. All business rules and database queries live here.

Rules: no Flask `request`/`session`/`render_template` inside `src/model/`; no database queries inside routes. Services raise `ValueError` with a short friendly message; controllers show it as a `danger` flash message (never a stack trace).

## Project structure

```
src/
  app.py                     entry point
  config.py                  SECRET_KEY and database URI
  controller/
    auth_utils.py            login_required, first_error, safe_url
    routes/                  auth, patient, appointment, doctor, clinical
  model/
    database.py              db object, init_db, seed_data
    models.py                all tables
    *_service.py             business logic
    schemas_*.py             Pydantic schemas
  view/
    templates/               Jinja2 pages (base.html + one per page)
    static/style.css
docs/                        traceability documents, report
tests/                       unittest test suite
deployment/                  course-required folder
```

## Getting started

```bash
pip install flask flask-sqlalchemy pydantic email-validator
python src/app.py
```

Open <http://127.0.0.1:5000>. Tables and development accounts are created automatically on the first run.
To reset the data, stop the app and delete `src/instance/clinic.db`. Add `instance/` and `__pycache__/` to `.gitignore`.

Set a real secret key outside development:

```bash
export SECRET_KEY="a-long-random-value"      # Windows PowerShell: $env:SECRET_KEY="..."
```

### Development accounts

All use the password `Passw0rd!` (development only - remove before any real use).

| Email | Role |
|---|---|
| admin@clinic.com | admin (no pages in this release) |
| frontdesk@clinic.com | front_desk |
| drsmith@clinic.com | doctor (Cardiology) |
| drjones@clinic.com | doctor (Dermatology) |
| patient@clinic.com | patient |

## Business rules

- Slots are 30 minutes, start on `:00` or `:30`, and must be in the future.
- Booking is allowed only if the weekday is not an unavailable day, the time is within working hours and outside the break, and no other pending/accepted appointment exists for the same doctor and time.
- Fee estimate: Consultation = doctor's fee; Follow-up = 50% of it.
- Status transitions: `pending` -> `accepted` / `declined` / `cancelled`; `accepted` -> `cancelled` / `completed`; `declined`, `cancelled`, `completed` are final.
- Passwords: at least 8 characters with a letter and a digit.
- Care plan status: `pending` -> `edited` (doctor approved) or `rejected`.

## Endpoints

| Blueprint | Endpoint | Method and path |
|---|---|---|
| auth | home, about, help_page | `GET /`, `/about`, `/help` |
| auth | register, login | `GET/POST /register`, `/login` |
| auth | logout | `GET /logout` |
| patient | dashboard | `GET /patient/dashboard` |
| patient | update_profile | `POST /patient/profile` |
| patient | create_plan | `POST /patient/care-plans/create` |
| appointments | search | `GET /doctors` |
| appointments | book | `GET/POST /appointments/book` |
| appointments | cancel, reschedule, decision | `POST /appointments/<id>/...` |
| appointments | frontdesk_book | `GET/POST /frontdesk/book` |
| doctor | workspace | `GET /doctor/workspace` |
| doctor | update_schedule, update_status | `POST /doctor/schedule`, `/doctor/status` |
| doctor | edit_care_plan, reject_care_plan | `POST /doctor/care-plans/<id>/edit`, `/reject` |
| clinical | record_visit | `GET/POST /clinical/appointment/<id>` |

The `url_for` endpoint names are a contract shared by the whole team - do not rename them.

## Testing

Automated tests use the standard library `unittest` with an in-memory database (no extra packages):

```bash
python -m unittest discover -s tests -v
```

| File | Covers |
|---|---|
| `test_services_clinical.py` | Schemas and clinical / doctor profile services |
| `test_routes_clinical.py` | Access control, status codes, redirects |
| `test_views.py` | Template content, form fields, banners |
| `test_end_to_end.py` | Multi-role flows (doctor documents a visit, patient sees it) |
| `test_error_handling.py` | Bad input never causes a 500 or stack trace |

`tests/base.py` holds shared helpers and the assumed form field names in one place.

### Manual checklist (accounts and patient portal)

1. [ ] App starts without errors; Home loads with navbar and search form.
2. [ ] Register with a weak password -> red banner explains the rule.
3. [ ] Register with an invalid email -> "Please enter a valid email address."
4. [ ] Register a valid patient -> green banner, redirected to Sign In.
5. [ ] Register again with the same email -> "An account with this email already exists".
6. [ ] Wrong password -> "Incorrect email or password."
7. [ ] Sign in as the new patient -> dashboard; navbar shows My Dashboard and Logout.
8. [ ] New dashboard shows empty states for appointments, records, prescriptions and bills.
9. [ ] Update profile -> green banner and new values shown; empty name -> friendly error.
10. [ ] Logout, then open `/patient/dashboard` -> redirected to Sign In with a message.
11. [ ] Doctor account opening `/patient/dashboard` -> "no permission" banner.
12. [ ] Admin sign in -> Home with an info banner.
13. [ ] Care plans: patient submits a plan -> **Pending review**; doctor edits and approves -> **Approved by doctor**; another plan rejected with a reason -> **Rejected** with the reason in notes.

## Team workflow

- Branch per member and slice: `feature/<name>-<slice>` (Phase 5: `<name>/phase-5`). Never delete a branch after merging.
- Small, meaningful commits spread over several days; detailed pull request descriptions.
- Each member edits only the files of their own slice.
- Each member adds `docs/phase4_traceability_<name>.md` mapping requirement IDs to what was built (file and function names).

## Limitations and future work

- No CSRF protection, HTTPS enforcement, session timeout or audit log yet.
- Admin role has no pages yet.
- Care plan dates are proposals only (free text `YYYY-MM-DD HH:MM`, comma separated); they do not create real appointments.
- Switching to MySQL only needs a different `SQLALCHEMY_DATABASE_URI` and a driver package.
- Ideas: turn approved care plan dates into real bookings, email reminders, messaging, admin panel.

## Team

Mohamed Alaa, Omar Hazem, Mohamed Fatouh - presented to Dr. Mohamed Sami Rakha.
