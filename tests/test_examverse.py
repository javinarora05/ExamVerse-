from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta

from config import Config
from extensions import db
from models import (
    Booking,
    Evaluation,
    Examination,
    ExaminationSlot,
    ExaminerAssignment,
    User,
    utc_now,
)
from seed import seed_initial_data
from services import (
    BusinessRuleError,
    book_slot_for_student,
    cancel_booking_for_student,
    create_slot_for_examiner,
    delete_slot_for_examiner,
    reassign_slot_examiner,
    reschedule_booking_by_admin,
    submit_evaluation,
)


def _login(client, email, password):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def test_admin_can_login_but_cannot_register(client):
    get_reg = client.get("/register/admin")
    assert get_reg.status_code == 403

    post_reg = client.post("/register/admin", data={"email": "x@examverse.edu"})
    assert post_reg.status_code == 403

    res = _login(client, "admin@examverse.edu", "Admin@123")
    assert res.status_code == 302
    assert "/admin/dashboard" in res.location


def test_examiner_registration_requires_admin_approval(client, app):
    res = client.post(
        "/register/examiner",
        data={
            "full_name": "Dr. Vikram Joshi",
            "email": "vikram@examverse.edu",
            "employee_id": "EMP-999",
            "department": "Computer Science",
            "designation": "Professor",
            "specialization": "Compilers",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200

    with app.app_context():
        ex = User.query.filter_by(email="vikram@examverse.edu").first()
        assert ex is not None
        assert ex.examiner_profile.approval_status == "pending"
        assert ex.is_approved_examiner is False

    _login(client, "vikram@examverse.edu", "Password123")
    # Pending examiner cannot access slot creation
    blocked = client.get("/examiner/slots/create", follow_redirects=False)
    assert blocked.status_code == 302
    assert "/examiner/dashboard" in blocked.location

    # Admin approves examiner
    client.post("/logout")
    _login(client, "admin@examverse.edu", "Admin@123")
    with app.app_context():
        ex_id = User.query.filter_by(email="vikram@examverse.edu").first().id
    approve_res = client.post(f"/admin/examiners/{ex_id}/approve", follow_redirects=True)
    assert approve_res.status_code == 200

    with app.app_context():
        ex = db.session.get(User, ex_id)
        assert ex.examiner_profile.approval_status == "approved"
        assert ex.is_approved_examiner is True


def test_student_registration_and_booking_and_full_status(client, app):
    reg = client.post(
        "/register/student",
        data={
            "full_name": "Neha Kapoor",
            "email": "neha.kapoor@examverse.edu",
            "roll_number": "CS2024999",
            "department": "Computer Science",
            "semester": 5,
            "phone": "9999999999",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert reg.status_code == 200

    _login(client, "neha.kapoor@examverse.edu", "Password123")

    with app.app_context():
        # SLT-1002 has max_capacity=1, available_seats=1
        slot_single = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()
        assert slot_single.available_seats == 1
        assert slot_single.status == "OPEN"
        slot_id = slot_single.id

    book_res = client.post(f"/student/slots/{slot_id}/book", follow_redirects=False)
    assert book_res.status_code == 302
    assert "/student/bookings" in book_res.location

    with app.app_context():
        slot_after = db.session.get(ExaminationSlot, slot_id)
        assert slot_after.available_seats == 0
        assert slot_after.status == "FULL"


def test_two_students_cannot_occupy_same_final_seat_concurrently(tmp_path):
    """Verify atomic SQL seat decrement prevents race-condition overbooking on SQLite."""
    db_file = tmp_path / "concurrent_test.db"

    class FileTestConfig(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"

    from app import create_app

    file_app = create_app(FileTestConfig)
    with file_app.app_context():
        db.create_all()
        seed_initial_data()
        slot = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()
        stu_a = User.query.filter_by(email="maya.lin@examverse.edu").first().id
        stu_b = User.query.filter_by(email="liam.carter@examverse.edu").first().id
        slot_id = slot.id

    def attempt_book(student_id):
        with file_app.app_context():
            student = db.session.get(User, student_id)
            try:
                book_slot_for_student(student, slot_id)
                return "SUCCESS"
            except BusinessRuleError:
                return "REJECTED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt_book, [stu_a, stu_b]))

    assert outcomes.count("SUCCESS") == 1
    assert outcomes.count("REJECTED") == 1

    with file_app.app_context():
        slot_final = db.session.get(ExaminationSlot, slot_id)
        assert slot_final.available_seats == 0
        assert slot_final.status == "FULL"
        active_count = Booking.query.filter(
            Booking.slot_id == slot_id, Booking.status != "CANCELLED"
        ).count()
        assert active_count == 1
        db.session.remove()
        db.engine.dispose()


def test_student_cannot_book_same_examination_twice(app):
    with app.app_context():
        # Aarav already has an active booking in EXM-CS301-VIVA (SLT-1001)
        aarav = User.query.filter_by(email="aarav.sharma@examverse.edu").first()
        slot_2 = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()
        try:
            book_slot_for_student(aarav, slot_2.id)
            assert False, "Expected BusinessRuleError for duplicate exam booking"
        except BusinessRuleError as exc:
            assert "already hold an active booking" in str(exc)


def test_booking_closes_after_deadline(app):
    with app.app_context():
        exam = Examination.query.filter_by(exam_code="EXM-CS301-VIVA").first()
        exam.booking_end = utc_now() - timedelta(minutes=5)
        db.session.commit()

        zara = User.query.filter_by(email="zara.patel@examverse.edu").first()
        slot = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()
        try:
            book_slot_for_student(zara, slot.id)
            assert False, "Expected booking to be blocked past booking_end"
        except BusinessRuleError as exc:
            assert "closed or outside" in str(exc)


def test_slot_creation_blocked_outside_window_and_edit_blocked_after_booking_starts(app):
    with app.app_context():
        examiner = User.query.filter_by(email="elena.vance@examverse.edu").first()
        exam = Examination.query.filter_by(exam_code="EXM-CS301-VIVA").first()

        # Window closed
        exam.slot_creation_end = utc_now() - timedelta(minutes=10)
        db.session.commit()
        try:
            create_slot_for_examiner(
                examiner,
                exam.id,
                date.today() + timedelta(days=5),
                time(10, 0),
                time(11, 0),
                "Lab Z",
                4,
            )
            assert False, "Expected slot creation to fail outside window"
        except BusinessRuleError as exc:
            assert "slot creation period" in str(exc)

        # Open slot creation while booking has NOT started yet -> create & delete works
        exam.slot_creation_end = utc_now() + timedelta(days=5)
        exam.booking_start = utc_now() + timedelta(days=1)
        db.session.commit()
        new_slot = create_slot_for_examiner(
            examiner,
            exam.id,
            date.today() + timedelta(days=5),
            time(10, 0),
            time(11, 0),
            "Lab Z",
            4,
        )
        assert new_slot.slot_code.startswith("SLT-")

        # Once booking begins, deleting even unbooked slot is blocked
        exam.booking_start = utc_now() - timedelta(minutes=1)
        db.session.commit()
        try:
            delete_slot_for_examiner(examiner, new_slot.id)
            assert False, "Expected slot deletion to be blocked once booking begins"
        except BusinessRuleError as exc:
            assert "after student booking has begun" in str(exc)


def test_examiner_cannot_evaluate_other_examiners_student(client, app):
    with app.app_context():
        # Booking BKG-2026-0001 belongs to Elena Vance's slot (SLT-1001)
        booking = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        marcus = User.query.filter_by(email="marcus.chen@examverse.edu").first()

        try:
            submit_evaluation(marcus, booking.id, {}, "Unauthorized attempt", direct_score=30)
            assert False, "Expected BusinessRuleError when evaluating another examiner's student"
        except BusinessRuleError as exc:
            assert "only evaluate students booked into your own slots" in str(exc)

    _login(client, "marcus.chen@examverse.edu", "Examiner@123")
    with app.app_context():
        b_id = Booking.query.filter_by(booking_reference="BKG-2026-0001").first().id
    res = client.get(f"/examiner/evaluate/{b_id}", follow_redirects=False)
    assert res.status_code == 302
    assert "/examiner/dashboard" in res.location


def test_students_and_examiners_cannot_access_admin_routes(client):
    _login(client, "aarav.sharma@examverse.edu", "Student@123")
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/courses").status_code == 403
    assert client.get("/admin/examiners").status_code == 403

    client.post("/logout")
    _login(client, "elena.vance@examverse.edu", "Examiner@123")
    assert client.get("/admin/dashboard").status_code == 403


def test_admin_can_reschedule_booking_and_reassign_examiner(app):
    with app.app_context():
        admin = User.query.filter_by(role="admin").first()
        booking = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        old_slot_id = booking.slot_id
        target_slot = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()

        reschedule_booking_by_admin(
            admin, booking.id, target_slot.id, "Lab conflict resolved"
        )

        old_slot = db.session.get(ExaminationSlot, old_slot_id)
        new_slot = db.session.get(ExaminationSlot, target_slot.id)
        assert booking.slot_id == new_slot.id
        assert booking.status == "RESCHEDULED"
        assert old_slot.available_seats == 4  # restored from 3 -> 4
        assert new_slot.available_seats == 0  # decremented 1 -> 0
        assert new_slot.status == "FULL"

        # Admin reassigns slot examiner in exceptional situation
        marcus = User.query.filter_by(email="marcus.chen@examverse.edu").first()
        reassign_slot_examiner(admin, new_slot.id, marcus.id, "Primary examiner unavailable")
        assert new_slot.examiner_id == marcus.id
        assignment = ExaminerAssignment.query.filter_by(
            examination_id=new_slot.examination_id, examiner_id=marcus.id, is_active=True
        ).first()
        assert assignment is not None


def test_evaluation_saved_and_published_results_displayed(client, app):
    with app.app_context():
        booking = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        elena = User.query.filter_by(email="elena.vance@examverse.edu").first()
        rubrics = list(booking.examination.rubrics)
        criterion_inputs = {r.id: (r.max_marks - 2, "Good explanation") for r in rubrics}
        ev = submit_evaluation(
            elena, booking.id, criterion_inputs, "Strong algorithmic intuition."
        )
        assert ev.total_marks == 44.0
        assert ev.max_marks == 50.0
        assert ev.grade == "A"
        assert ev.is_published is False  # EXM-CS301-VIVA not published yet

        exam_id = booking.examination_id
        ev_id = ev.id

    # Student checks results before publication -> should not see unpublished evaluation
    _login(client, "aarav.sharma@examverse.edu", "Student@123")
    res_before = client.get("/student/results")
    assert b"Algorithms Oral Viva Defense" in res_before.data
    assert b"Pending Publication" in res_before.data

    # Admin publishes results
    client.post("/logout")
    _login(client, "admin@examverse.edu", "Admin@123")
    client.post(f"/admin/examinations/{exam_id}/toggle-results")

    client.post("/logout")
    _login(client, "aarav.sharma@examverse.edu", "Student@123")
    res_after = client.get("/student/results")
    assert b"44.0 / 50.0" in res_after.data
    scorecard_res = client.get(f"/student/results/{ev_id}/scorecard")
    assert scorecard_res.status_code == 200
    assert b"EXAMVERSE OFFICIAL SCORECARD" in scorecard_res.data


def test_cancelled_booking_preserves_history_and_deadline_enforced(app):
    with app.app_context():
        aarav = User.query.filter_by(email="aarav.sharma@examverse.edu").first()
        booking = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        slot_id = booking.slot_id

        cancel_booking_for_student(aarav, booking.id, reason="Schedule clash")

        preserved = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        assert preserved is not None
        assert preserved.status == "CANCELLED"
        assert preserved.cancelled_at is not None
        assert preserved.cancellation_reason == "Schedule clash"

        slot = db.session.get(ExaminationSlot, slot_id)
        assert slot.available_seats == 4

        # Now book again on SLT-1002 and expire cancellation deadline -> cancellation blocked
        slot_2 = ExaminationSlot.query.filter_by(slot_code="SLT-1002").first()
        new_booking = book_slot_for_student(aarav, slot_2.id)
        new_booking.examination.cancellation_deadline = utc_now() - timedelta(minutes=1)
        db.session.commit()

        try:
            cancel_booking_for_student(aarav, new_booking.id)
            assert False, "Expected cancellation after deadline to fail"
        except BusinessRuleError as exc:
            assert "cancellation deadline" in str(exc)


def test_cross_role_access_and_unauthenticated_and_scorecard_isolation(client, app):
    # Unauthenticated access redirects to /login
    for protected in [
        "/admin/dashboard",
        "/examiner/dashboard",
        "/student/dashboard",
    ]:
        r = client.get(protected, follow_redirects=False)
        assert r.status_code == 302
        assert "/login" in r.location

    # Student cannot access examiner routes or another student's scorecard
    _login(client, "maya.lin@examverse.edu", "Student@123")
    assert client.get("/examiner/dashboard").status_code == 403
    assert client.get("/examiner/slots").status_code == 403
    with app.app_context():
        ev = Evaluation.query.first()
        ev_id = ev.id
    other_sc = client.get(f"/student/results/{ev_id}/scorecard", follow_redirects=False)
    assert other_sc.status_code == 302
    assert "/student/results" in other_sc.location

    # Examiner cannot access student routes
    client.post("/logout")
    _login(client, "elena.vance@examverse.edu", "Examiner@123")
    assert client.get("/student/dashboard").status_code == 403
    assert client.get("/student/bookings").status_code == 403


def test_admin_course_exam_rubric_gate_search_and_examiner_deactivation(client, app):
    _login(client, "admin@examverse.edu", "Admin@123")

    # Create, edit, and delete an unused course
    r = client.post(
        "/admin/courses/create",
        data={
            "code": "CS499",
            "title": "Quantum Computing Intro",
            "department": "Computer Science",
            "semester": 7,
            "credits": 3,
            "description": "Qubits and gates.",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"CS499" in r.data

    with app.app_context():
        from models import Course, ExaminationRubric

        c = Course.query.filter_by(code="CS499").first()
        assert c is not None
        cid = c.id

    # Edit course
    r = client.post(
        f"/admin/courses/{cid}/edit",
        data={
            "code": "CS499",
            "title": "Quantum Algorithms",
            "department": "Computer Science",
            "semester": 7,
            "credits": 4,
            "description": "Updated",
            "is_active": "y",
        },
        follow_redirects=True,
    )
    assert b"Quantum Algorithms" in r.data

    # Create examination under CS499 with future booking start so examiner can edit/delete slot
    now = utc_now()
    r = client.post(
        "/admin/examinations/create",
        data={
            "exam_code": "EXM-Q1",
            "title": "Quantum Project Demo",
            "course_id": cid,
            "exam_type": "Project Demo",
            "description": "Demo",
            "max_marks": 50,
            "passing_marks": 20,
            "duration_minutes": 30,
            "slot_creation_start": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "slot_creation_end": (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M"),
            "booking_start": (now + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
            "booking_end": (now + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M"),
            "cancellation_deadline": (now + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M"),
            "slot_creation_open": "y",
            "booking_open": "y",
            "status": "Active",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"EXM-Q1" in r.data

    with app.app_context():
        exam = Examination.query.filter_by(exam_code="EXM-Q1").first()
        assert exam is not None
        eid = exam.id
        elena = User.query.filter_by(email="elena.vance@examverse.edu").first()
        elena_id = elena.id

    # Add, edit, and delete rubric
    client.post(
        f"/admin/examinations/{eid}/rubrics/add",
        data={"criterion_name": "Circuit Design", "description": "Clean gates", "max_marks": 25, "display_order": 1},
        follow_redirects=True,
    )
    with app.app_context():
        rubric = ExaminationRubric.query.filter_by(examination_id=eid).first()
        assert rubric is not None
        rid = rubric.id
    r = client.post(
        f"/admin/examinations/{eid}/rubrics/{rid}/edit",
        data={"criterion_name": "Circuit Clarity", "description": "Updated", "max_marks": 30, "display_order": 1},
        follow_redirects=True,
    )
    assert b"Circuit Clarity" in r.data

    # Assign examiner, toggle gates
    client.post(f"/admin/examinations/{eid}/assign-examiner", data={"examiner_id": elena_id})
    client.post(f"/admin/examinations/{eid}/toggle-slot-creation")
    with app.app_context():
        assert db.session.get(Examination, eid).slot_creation_open is False
    client.post(f"/admin/examinations/{eid}/toggle-slot-creation")
    with app.app_context():
        assert db.session.get(Examination, eid).slot_creation_open is True

    # Global search by name and numeric ID
    s_res = client.get("/admin/search?q=Quantum")
    assert b"EXM-Q1" in s_res.data
    id_res = client.get(f"/admin/search?q={elena_id}")
    assert b"Elena Vance" in id_res.data

    # Deactivate & reactivate examiner
    client.post(f"/admin/examiners/{elena_id}/deactivate")
    client.post("/logout")
    deact_login = _login(client, "elena.vance@examverse.edu", "Examiner@123")
    assert deact_login.status_code == 403

    _login(client, "admin@examverse.edu", "Admin@123")
    client.post(f"/admin/examiners/{elena_id}/approve")
    client.post("/logout")

    # Examiner creates, edits, and deletes slot before booking begins
    _login(client, "elena.vance@examverse.edu", "Examiner@123")
    slot_res = client.post(
        "/examiner/slots/create",
        data={
            "examination_id": eid,
            "slot_date": (date.today() + timedelta(days=3)).strftime("%Y-%m-%d"),
            "start_time": "10:00",
            "end_time": "11:00",
            "venue": "Quantum Lab 1",
            "max_capacity": 4,
        },
        follow_redirects=True,
    )
    assert b"Quantum Lab 1" in slot_res.data
    with app.app_context():
        s = ExaminationSlot.query.filter_by(examination_id=eid).first()
        assert s is not None
        sid = s.id

    edit_res = client.post(
        f"/examiner/slots/{sid}/edit",
        data={
            "examination_id": eid,
            "slot_date": (date.today() + timedelta(days=3)).strftime("%Y-%m-%d"),
            "start_time": "11:00",
            "end_time": "12:00",
            "venue": "Quantum Lab 2",
            "max_capacity": 6,
        },
        follow_redirects=True,
    )
    assert b"Quantum Lab 2" in edit_res.data

    del_res = client.post(f"/examiner/slots/{sid}/delete", follow_redirects=True)
    assert del_res.status_code == 200
    with app.app_context():
        assert db.session.get(ExaminationSlot, sid) is None

    # Admin deletes unused course CS499 cleanly
    client.post("/logout")
    _login(client, "admin@examverse.edu", "Admin@123")
    client.post(f"/admin/courses/{cid}/delete", follow_redirects=True)
    with app.app_context():
        assert db.session.get(Course, cid) is None


def test_student_profile_filters_cancel_and_csrf_enforcement(client, app, tmp_path):
    # Student profile update, search/filter, and HTTP cancel
    _login(client, "aarav.sharma@examverse.edu", "Student@123")
    prof_res = client.post(
        "/student/profile",
        data={
            "full_name": "Aarav S. Sharma",
            "department": "Computer Science",
            "semester": 6,
            "phone": "+91-9000011111",
            "bio": "Systems enthusiast.",
        },
        follow_redirects=True,
    )
    assert prof_res.status_code == 200
    assert b"Aarav S. Sharma" in prof_res.data

    filt = client.get("/student/examinations?exam_type=Viva&q=Algorithms")
    assert b"EXM-CS301-VIVA" in filt.data

    with app.app_context():
        b = Booking.query.filter_by(booking_reference="BKG-2026-0001").first()
        bid = b.id

    cancel_res = client.post(
        f"/student/bookings/{bid}/cancel",
        data={"cancellation_reason": "Need afternoon slot"},
        follow_redirects=True,
    )
    assert cancel_res.status_code == 200
    assert b"Need afternoon slot" in cancel_res.data

    # Verify CSRF protection rejects missing CSRF token under production Config
    db_file = tmp_path / "csrf_audit.db"

    class CsrfAuditConfig(Config):
        TESTING = True
        WTF_CSRF_ENABLED = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"

    from app import create_app

    csrf_app = create_app(CsrfAuditConfig)
    with csrf_app.app_context():
        db.create_all()
        seed_initial_data()
    csrf_client = csrf_app.test_client()
    bad_post = csrf_client.post(
        "/login",
        data={"email": "admin@examverse.edu", "password": "Admin@123"},
    )
    assert bad_post.status_code == 400
    with csrf_app.app_context():
        db.session.remove()
        db.engine.dispose()

