from datetime import date, time, timedelta

from extensions import db
from models import (
    Booking,
    BookingAuditLog,
    Course,
    Evaluation,
    EvaluationCriterionScore,
    Examination,
    ExaminationRubric,
    ExaminationSlot,
    ExaminerAssignment,
    ExaminerProfile,
    StudentProfile,
    User,
    utc_now,
)


def seed_initial_data():
    """Populate default admin, sample courses, examinations, rubrics, users, slots, and bookings."""
    if User.query.filter_by(role="admin").first() is not None:
        return

    now = utc_now()

    # 1. Default Admin (public admin registration is disabled)
    admin = User(
        user_code="ADM-0001",
        email="admin@examverse.edu",
        full_name="System Administrator",
        role="admin",
        is_active=True,
    )
    admin.set_password("Admin@123")
    db.session.add(admin)
    db.session.flush()

    # 2. Sample Examiners (two approved, one pending admin review)
    examiner_1 = User(
        user_code="EXM-0001",
        email="elena.vance@examverse.edu",
        full_name="Dr. Elena Vance",
        role="examiner",
        is_active=True,
    )
    examiner_1.set_password("Examiner@123")
    db.session.add(examiner_1)
    db.session.flush()
    db.session.add(
        ExaminerProfile(
            user_id=examiner_1.id,
            employee_id="EMP-101",
            department="Computer Science",
            designation="Associate Professor",
            specialization="Distributed Systems & Algorithms",
            approval_status="approved",
            approved_by_id=admin.id,
            approved_at=now - timedelta(days=5),
        )
    )

    examiner_2 = User(
        user_code="EXM-0002",
        email="marcus.chen@examverse.edu",
        full_name="Prof. Marcus Chen",
        role="examiner",
        is_active=True,
    )
    examiner_2.set_password("Examiner@123")
    db.session.add(examiner_2)
    db.session.flush()
    db.session.add(
        ExaminerProfile(
            user_id=examiner_2.id,
            employee_id="EMP-102",
            department="Software Engineering",
            designation="Assistant Professor",
            specialization="Web Architectures & Cloud Labs",
            approval_status="approved",
            approved_by_id=admin.id,
            approved_at=now - timedelta(days=4),
        )
    )

    examiner_3 = User(
        user_code="EXM-0003",
        email="priya.nair@examverse.edu",
        full_name="Dr. Priya Nair",
        role="examiner",
        is_active=True,
    )
    examiner_3.set_password("Examiner@123")
    db.session.add(examiner_3)
    db.session.flush()
    db.session.add(
        ExaminerProfile(
            user_id=examiner_3.id,
            employee_id="EMP-103",
            department="Artificial Intelligence",
            designation="Senior Lecturer",
            specialization="Deep Learning & Computer Vision",
            approval_status="pending",
        )
    )

    # 3. Sample Students
    student_specs = [
        ("STU-0001", "aarav.sharma@examverse.edu", "Aarav Sharma", "CS2024001", "Computer Science", 5),
        ("STU-0002", "maya.lin@examverse.edu", "Maya Lin", "CS2024002", "Computer Science", 5),
        ("STU-0003", "liam.carter@examverse.edu", "Liam Carter", "SE2024014", "Software Engineering", 6),
        ("STU-0004", "zara.patel@examverse.edu", "Zara Patel", "AI2024008", "Artificial Intelligence", 5),
    ]
    students = []
    for code, email, name, roll, dept, sem in student_specs:
        stu = User(
            user_code=code,
            email=email,
            full_name=name,
            role="student",
            is_active=True,
        )
        stu.set_password("Student@123")
        db.session.add(stu)
        db.session.flush()
        db.session.add(
            StudentProfile(
                user_id=stu.id,
                roll_number=roll,
                department=dept,
                semester=sem,
                phone="+91-9876543210",
                bio=f"{dept} undergraduate preparing for semester assessments.",
            )
        )
        students.append(stu)

    # 4. Sample Courses
    courses_data = [
        ("CS301", "Data Structures & Algorithms", "Computer Science", 5, 4, "Core algorithmic analysis, graphs, trees, and dynamic programming."),
        ("CS405", "Full-Stack Web Engineering", "Software Engineering", 6, 4, "Server-side web apps, relational design, security, and testing."),
        ("AI310", "Machine Learning Foundations", "Artificial Intelligence", 5, 4, "Supervised/unsupervised learning, feature engineering, and model evaluation."),
        ("SE402", "Software Architecture & Quality", "Software Engineering", 6, 3, "Architectural patterns, verification, and system reliability."),
    ]
    courses = {}
    for code, title, dept, sem, credits, desc in courses_data:
        c = Course(
            code=code,
            title=title,
            department=dept,
            semester=sem,
            credits=credits,
            description=desc,
            is_active=True,
            created_by_id=admin.id,
        )
        db.session.add(c)
        db.session.flush()
        courses[code] = c

    # 5. Sample Examinations (all 4 mandatory exam types)
    exam_1 = Examination(
        exam_code="EXM-CS301-VIVA",
        title="Algorithms Oral Viva Defense",
        course_id=courses["CS301"].id,
        exam_type="Viva",
        description="One-on-one oral defense covering graph traversal, shortest paths, and complexity proofs.",
        max_marks=50,
        passing_marks=20,
        duration_minutes=25,
        slot_creation_start=now - timedelta(days=3),
        slot_creation_end=now + timedelta(days=10),
        booking_start=now - timedelta(days=2),
        booking_end=now + timedelta(days=12),
        cancellation_deadline=now + timedelta(days=9),
        slot_creation_open=True,
        booking_open=True,
        results_published=False,
        status="Active",
        created_by_id=admin.id,
    )

    exam_2 = Examination(
        exam_code="EXM-CS405-PRAC",
        title="Full-Stack Flask Lab Practical",
        course_id=courses["CS405"].id,
        exam_type="Practical",
        description="Live coding practical on relational schema design, Flask routes, and transaction integrity.",
        max_marks=100,
        passing_marks=40,
        duration_minutes=60,
        slot_creation_start=now - timedelta(days=3),
        slot_creation_end=now + timedelta(days=14),
        booking_start=now - timedelta(days=2),
        booking_end=now + timedelta(days=15),
        cancellation_deadline=now + timedelta(days=11),
        slot_creation_open=True,
        booking_open=True,
        results_published=False,
        status="Active",
        created_by_id=admin.id,
    )

    exam_3 = Examination(
        exam_code="EXM-AI310-DEMO",
        title="ML Capstone Project Demo",
        course_id=courses["AI310"].id,
        exam_type="Project Demo",
        description="Live demonstration of trained ML pipelines, metrics analysis, and edge-case walkthrough.",
        max_marks=100,
        passing_marks=45,
        duration_minutes=40,
        slot_creation_start=now - timedelta(days=2),
        slot_creation_end=now + timedelta(days=14),
        booking_start=now - timedelta(days=1),
        booking_end=now + timedelta(days=16),
        cancellation_deadline=now + timedelta(days=12),
        slot_creation_open=True,
        booking_open=True,
        results_published=False,
        status="Active",
        created_by_id=admin.id,
    )

    exam_4 = Examination(
        exam_code="EXM-SE402-ASSESS",
        title="Architecture Review Assessment",
        course_id=courses["SE402"].id,
        exam_type="Assessment",
        description="Structured evaluation of system design blueprints, trade-off logs, and test strategy.",
        max_marks=50,
        passing_marks=20,
        duration_minutes=30,
        slot_creation_start=now - timedelta(days=14),
        slot_creation_end=now - timedelta(days=3),
        booking_start=now - timedelta(days=12),
        booking_end=now - timedelta(days=2),
        cancellation_deadline=now - timedelta(days=4),
        slot_creation_open=False,
        booking_open=False,
        results_published=True,
        status="Completed",
        created_by_id=admin.id,
    )

    db.session.add_all([exam_1, exam_2, exam_3, exam_4])
    db.session.flush()

    # 6. Examiner Assignments
    assignments = [
        ExaminerAssignment(examination_id=exam_1.id, examiner_id=examiner_1.id, assigned_by_id=admin.id),
        ExaminerAssignment(examination_id=exam_2.id, examiner_id=examiner_2.id, assigned_by_id=admin.id),
        ExaminerAssignment(examination_id=exam_2.id, examiner_id=examiner_1.id, assigned_by_id=admin.id),
        ExaminerAssignment(examination_id=exam_3.id, examiner_id=examiner_1.id, assigned_by_id=admin.id),
        ExaminerAssignment(examination_id=exam_4.id, examiner_id=examiner_2.id, assigned_by_id=admin.id),
    ]
    db.session.add_all(assignments)

    # 7. Examination Rubrics
    rubrics_e1 = [
        ExaminationRubric(examination_id=exam_1.id, criterion_name="Algorithmic Complexity Analysis", description="Time and space complexity justification.", max_marks=20, display_order=1),
        ExaminationRubric(examination_id=exam_1.id, criterion_name="Problem Solving & Edge Cases", description="Handling corner cases and trace walkthrough.", max_marks=20, display_order=2),
        ExaminationRubric(examination_id=exam_1.id, criterion_name="Technical Communication", description="Clarity and precision during oral defense.", max_marks=10, display_order=3),
    ]
    rubrics_e2 = [
        ExaminationRubric(examination_id=exam_2.id, criterion_name="Database & Schema Modeling", description="Normalization, constraints, and indexes.", max_marks=35, display_order=1),
        ExaminationRubric(examination_id=exam_2.id, criterion_name="Backend Logic & Security", description="Validation, RBAC, and transaction safety.", max_marks=40, display_order=2),
        ExaminationRubric(examination_id=exam_2.id, criterion_name="UI & Code Readability", description="Template structure and clean maintainability.", max_marks=25, display_order=3),
    ]
    rubrics_e3 = [
        ExaminationRubric(examination_id=exam_3.id, criterion_name="Model Design & Feature Pipeline", description="Sound preprocessing and baseline comparison.", max_marks=40, display_order=1),
        ExaminationRubric(examination_id=exam_3.id, criterion_name="Live Demo Execution", description="Reproducible inference and metric validation.", max_marks=40, display_order=2),
        ExaminationRubric(examination_id=exam_3.id, criterion_name="Q&A Defense", description="Understanding of limitations and tuning.", max_marks=20, display_order=3),
    ]
    rubrics_e4 = [
        ExaminationRubric(examination_id=exam_4.id, criterion_name="Architecture Blueprint", description="Component boundaries and data flow.", max_marks=25, display_order=1),
        ExaminationRubric(examination_id=exam_4.id, criterion_name="Quality & Risk Mitigation", description="Testing strategy and failure-mode coverage.", max_marks=25, display_order=2),
    ]
    db.session.add_all(rubrics_e1 + rubrics_e2 + rubrics_e3 + rubrics_e4)
    db.session.flush()

    # 8. Sample Slots
    today = date.today()
    slot_1 = ExaminationSlot(
        slot_code="SLT-1001",
        examination_id=exam_1.id,
        examiner_id=examiner_1.id,
        slot_date=today + timedelta(days=3),
        start_time=time(10, 0),
        end_time=time(11, 30),
        venue="Arena Lab A-204",
        max_capacity=4,
        available_seats=3,
        status="OPEN",
    )
    slot_2 = ExaminationSlot(
        slot_code="SLT-1002",
        examination_id=exam_1.id,
        examiner_id=examiner_1.id,
        slot_date=today + timedelta(days=4),
        start_time=time(14, 0),
        end_time=time(15, 30),
        venue="Arena Lab A-204",
        max_capacity=1,
        available_seats=1,
        status="OPEN",
    )
    slot_3 = ExaminationSlot(
        slot_code="SLT-1003",
        examination_id=exam_2.id,
        examiner_id=examiner_2.id,
        slot_date=today + timedelta(days=5),
        start_time=time(9, 30),
        end_time=time(11, 30),
        venue="Cyber Pod B-101",
        max_capacity=5,
        available_seats=4,
        status="OPEN",
    )
    slot_4 = ExaminationSlot(
        slot_code="SLT-1004",
        examination_id=exam_3.id,
        examiner_id=examiner_1.id,
        slot_date=today + timedelta(days=6),
        start_time=time(11, 0),
        end_time=time(13, 0),
        venue="AI Innovation Deck C-302",
        max_capacity=3,
        available_seats=3,
        status="OPEN",
    )
    slot_5 = ExaminationSlot(
        slot_code="SLT-1005",
        examination_id=exam_4.id,
        examiner_id=examiner_2.id,
        slot_date=today - timedelta(days=3),
        start_time=time(15, 0),
        end_time=time(16, 30),
        venue="Design Studio D-110",
        max_capacity=3,
        available_seats=2,
        status="CLOSED",
    )
    db.session.add_all([slot_1, slot_2, slot_3, slot_4, slot_5])
    db.session.flush()

    # 9. Sample Bookings & Historical Evaluation
    booking_1 = Booking(
        booking_reference="BKG-2026-0001",
        student_id=students[0].id,
        examination_id=exam_1.id,
        slot_id=slot_1.id,
        status="BOOKED",
        booked_at=now - timedelta(hours=18),
    )
    booking_2 = Booking(
        booking_reference="BKG-2026-0002",
        student_id=students[1].id,
        examination_id=exam_2.id,
        slot_id=slot_3.id,
        status="BOOKED",
        booked_at=now - timedelta(hours=12),
    )
    booking_3 = Booking(
        booking_reference="BKG-2026-0003",
        student_id=students[0].id,
        examination_id=exam_4.id,
        slot_id=slot_5.id,
        status="COMPLETED",
        booked_at=now - timedelta(days=7),
    )
    db.session.add_all([booking_1, booking_2, booking_3])
    db.session.flush()

    db.session.add_all([
        BookingAuditLog(booking_id=booking_1.id, actor_id=students[0].id, action="BOOKED", details="Initial slot reservation on SLT-1001."),
        BookingAuditLog(booking_id=booking_2.id, actor_id=students[1].id, action="BOOKED", details="Initial slot reservation on SLT-1003."),
        BookingAuditLog(booking_id=booking_3.id, actor_id=students[0].id, action="BOOKED", details="Initial slot reservation on SLT-1005."),
    ])

    # Published evaluation for booking_3
    evaluation = Evaluation(
        booking_id=booking_3.id,
        examination_id=exam_4.id,
        slot_id=slot_5.id,
        student_id=students[0].id,
        examiner_id=examiner_2.id,
        total_marks=44.0,
        max_marks=50.0,
        grade="A+",
        remarks="Clear layered architecture diagram and thorough edge-case test plan.",
        is_published=True,
        evaluated_at=now - timedelta(days=2),
    )
    db.session.add(evaluation)
    db.session.flush()

    db.session.add_all([
        EvaluationCriterionScore(
            evaluation_id=evaluation.id,
            rubric_id=rubrics_e4[0].id,
            marks_awarded=22.0,
            comment="Well-defined service boundaries.",
        ),
        EvaluationCriterionScore(
            evaluation_id=evaluation.id,
            rubric_id=rubrics_e4[1].id,
            marks_awarded=22.0,
            comment="Strong concurrency & validation checks.",
        ),
    ])

    db.session.commit()
