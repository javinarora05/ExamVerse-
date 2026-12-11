# EXAMVERSE — Examination Management Portal (EMP)

A production-quality, Gameverse-inspired **Examination Management Portal** built with **Python Flask**, **SQLAlchemy (SQLite)**, **Flask-Login**, **Flask-WTF**, **Jinja2**, and **Bootstrap 5**.

---

## Core Architecture & Stack

- **Backend:** Python 3.12, Flask 3.1, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF + server-side validation), Werkzeug password hashing
- **Database:** SQLite (`instance/examverse.db`) generated programmatically via SQLAlchemy models and auto-seeded on first launch
- **Frontend:** Server-rendered Jinja2 templates, Bootstrap 5 (dark Gameverse-inspired palette with custom CSS variables in `static/css/style.css`), Bootstrap Icons
- **Business Logic:** Pure server-side routes and transactional service modules (`services/booking_service.py`, `services/slot_service.py`, `services/evaluation_service.py`)

---

## Quick Start (Local Execution)

```bash
cd examverse
pip install -r requirements.txt
python app.py
```

Open your browser at `http://127.0.0.1:5000`.
On startup, `app.py` automatically creates `instance/examverse.db`, initializes all tables, and seeds demo accounts, courses, examinations, rubrics, slots, bookings, and a published evaluation.

---

## Demo Credentials

| Role | Email | Password | Notes |
| --- | --- | --- | --- |
| **Admin** | `admin@examverse.edu` | `Admin@123` | Pre-seeded only; public admin registration is disabled (`403`) |
| **Examiner (Approved)** | `elena.vance@examverse.edu` | `Examiner@123` | Assigned to Viva, Practical, and Project Demo exams |
| **Examiner (Approved)** | `marcus.chen@examverse.edu` | `Examiner@123` | Assigned to Practical & Assessment exams |
| **Examiner (Pending)** | `priya.nair@examverse.edu` | `Examiner@123` | Demonstrates pending approval workflow |
| **Student** | `aarav.sharma@examverse.edu` | `Student@123` | Has sample active booking & published scorecard |
| **Student** | `maya.lin@examverse.edu` | `Student@123` | Sample student account |
| **Student** | `liam.carter@examverse.edu` | `Student@123` | Sample student account |
| **Student** | `zara.patel@examverse.edu` | `Student@123` | Sample student account |

---

## Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    User ||--o| StudentProfile : has
    User ||--o| ExaminerProfile : has
    User ||--o{ Course : creates
    Course ||--o{ Examination : contains
    Examination ||--o{ ExaminationRubric : defines
    Examination ||--o{ ExaminerAssignment : assigns
    User ||--o{ ExaminerAssignment : assigned_to
    Examination ||--o{ ExaminationSlot : schedules
    User ||--o{ ExaminationSlot : conducts
    ExaminationSlot ||--o{ Booking : holds
    User ||--o{ Booking : books
    Examination ||--o{ Booking : receives
    Booking ||--o| Evaluation : produces
    Booking ||--o{ BookingAuditLog : logs
    Evaluation ||--o{ EvaluationCriterionScore : breaks_down
    ExaminationRubric ||--o{ EvaluationCriterionScore : scored_against
```

---

## Key Business Rules Enforced

1. **Zero Overbooking (Atomic SQL Update):** `book_slot_for_student` executes an atomic `UPDATE examination_slots SET available_seats = available_seats - 1 ... WHERE available_seats > 0 AND status = 'OPEN'` so concurrent requests cannot claim the same final seat.
2. **Automatic FULL Transition:** Slots transition between `OPEN` and `FULL` automatically when seats reach `0` or are freed via cancellation/reschedule.
3. **One Active Booking Per Exam Per Student:** Enforced both in the booking service and at the database level via SQLite partial unique index `uq_active_booking_per_student_exam` (`WHERE status != 'CANCELLED'`).
4. **Window Gating:** Slot creation and student booking are strictly validated against `slot_creation_open` / `slot_creation_start..end` and `booking_open` / `booking_start..end`.
5. **Cancellation History & Deadlines:** Cancelled bookings remain permanently in `bookings` (`status='CANCELLED'`, `cancelled_at`, `cancellation_reason`) and are blocked once `cancellation_deadline` passes.
6. **Examiner Isolation & Approval:** Only `approved` examiners can create slots or evaluate students, and `submit_evaluation` strictly verifies `booking.slot.examiner_id == current_user.id`.
7. **Admin Overrides:** Administrators can reschedule bookings across open slots of the same exam and reassign slot examiners in exceptional situations, with full `BookingAuditLog` tracking.

---

## Running Automated Tests

```bash
cd examverse
pytest -v
```

The test suite in `tests/test_examverse.py` verifies authentication restrictions, examiner approval workflow, concurrent last-seat booking protection, duplicate booking prevention, timeline deadlines, cross-examiner evaluation isolation, RBAC enforcement, rescheduling, result publication, and cancellation history preservation.

---

## AI-Assisted Development Disclosure

This application architecture, SQLAlchemy models, transactional services, Jinja2 templates, and pytest verification suite were developed with AI engineering assistance and verified locally via automated tests.
