from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from extensions import db
from forms import (
    AssignExaminerForm,
    CourseForm,
    ExaminationForm,
    ReassignSlotExaminerForm,
    RescheduleBookingForm,
    RubricForm,
)
from models import (
    Booking,
    BookingAuditLog,
    Course,
    Evaluation,
    Examination,
    ExaminationRubric,
    ExaminationSlot,
    ExaminerAssignment,
    ExaminerProfile,
    StudentProfile,
    User,
    utc_now,
)
from services import (
    BusinessRuleError,
    reassign_slot_examiner,
    reschedule_booking_by_admin,
    role_required,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    stats = {
        "total_courses": Course.query.count(),
        "total_examinations": Examination.query.count(),
        "total_examiners": User.query.filter_by(role="examiner").count(),
        "total_students": User.query.filter_by(role="student").count(),
        "total_slots": ExaminationSlot.query.count(),
        "total_bookings": Booking.query.count(),
        "active_bookings": Booking.query.filter(Booking.status != "CANCELLED").count(),
        "pending_examiners": ExaminerProfile.query.filter_by(approval_status="pending").count(),
    }

    exam_type_counts = (
        db.session.query(Examination.exam_type, func.count(Examination.id))
        .group_by(Examination.exam_type)
        .all()
    )
    pending_examiner_list = (
        User.query.join(ExaminerProfile, User.id == ExaminerProfile.user_id)
        .filter(ExaminerProfile.approval_status == "pending")
        .order_by(User.created_at.desc())
        .limit(5)
        .all()
    )
    recent_examinations = (
        Examination.query.order_by(Examination.created_at.desc()).limit(5).all()
    )
    recent_logs = (
        BookingAuditLog.query.order_by(BookingAuditLog.created_at.desc()).limit(8).all()
    )

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        exam_type_counts=exam_type_counts,
        pending_examiner_list=pending_examiner_list,
        recent_examinations=recent_examinations,
        recent_logs=recent_logs,
    )


# ---------------------------------------------------------------------------
# Course Management
# ---------------------------------------------------------------------------


@admin_bp.route("/courses")
@role_required("admin")
def courses():
    q = request.args.get("q", "").strip()
    query = Course.query
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Course.code.ilike(like_term),
                Course.title.ilike(like_term),
                Course.department.ilike(like_term),
            )
        )
    course_list = query.order_by(Course.code.asc()).all()
    return render_template("admin/courses.html", courses=course_list, q=q)


@admin_bp.route("/courses/create", methods=["GET", "POST"])
@role_required("admin")
def create_course():
    form = CourseForm()
    if form.validate_on_submit():
        code = form.code.data.strip().upper()
        if Course.query.filter_by(code=code).first() is not None:
            flash(f"Course code '{code}' already exists.", "danger")
            return render_template("admin/course_form.html", form=form, mode="create")

        course = Course(
            code=code,
            title=form.title.data.strip(),
            department=form.department.data,
            semester=form.semester.data,
            credits=form.credits.data,
            description=(form.description.data or "").strip() or None,
            is_active=form.is_active.data,
            created_by_id=current_user.id,
        )
        db.session.add(course)
        db.session.commit()
        flash(f"Course {course.code} created successfully.", "success")
        return redirect(url_for("admin.courses"))

    return render_template("admin/course_form.html", form=form, mode="create")


@admin_bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_course(course_id):
    course = db.get_or_404(Course, course_id)
    form = CourseForm(obj=course)
    if form.validate_on_submit():
        new_code = form.code.data.strip().upper()
        conflict = Course.query.filter(Course.code == new_code, Course.id != course.id).first()
        if conflict is not None:
            flash(f"Another course already uses code '{new_code}'.", "danger")
            return render_template("admin/course_form.html", form=form, mode="edit", course=course)

        course.code = new_code
        course.title = form.title.data.strip()
        course.department = form.department.data
        course.semester = form.semester.data
        course.credits = form.credits.data
        course.description = (form.description.data or "").strip() or None
        course.is_active = form.is_active.data
        db.session.commit()
        flash(f"Course {course.code} updated.", "success")
        return redirect(url_for("admin.courses"))

    return render_template("admin/course_form.html", form=form, mode="edit", course=course)


@admin_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@role_required("admin")
def delete_course(course_id):
    course = db.get_or_404(Course, course_id)
    has_bookings = (
        Booking.query.join(Examination)
        .filter(Examination.course_id == course.id)
        .first()
        is not None
    )
    if has_bookings:
        flash(
            "Cannot delete this course because examinations under it have existing bookings.",
            "danger",
        )
        return redirect(url_for("admin.courses"))

    db.session.delete(course)
    db.session.commit()
    flash(f"Course {course.code} deleted.", "info")
    return redirect(url_for("admin.courses"))


# ---------------------------------------------------------------------------
# Examination, Rubric, Timeline & Examiner Assignment Management
# ---------------------------------------------------------------------------


@admin_bp.route("/examinations")
@role_required("admin")
def examinations():
    q = request.args.get("q", "").strip()
    exam_type = request.args.get("exam_type", "").strip()
    status = request.args.get("status", "").strip()

    query = Examination.query.join(Course)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Examination.exam_code.ilike(like_term),
                Examination.title.ilike(like_term),
                Course.code.ilike(like_term),
                Course.title.ilike(like_term),
            )
        )
    if exam_type:
        query = query.filter(Examination.exam_type == exam_type)
    if status:
        query = query.filter(Examination.status == status)

    exam_list = query.order_by(Examination.created_at.desc()).all()
    return render_template(
        "admin/examinations.html",
        examinations=exam_list,
        q=q,
        exam_type=exam_type,
        status=status,
    )


def _populate_course_choices(form):
    courses = Course.query.order_by(Course.code.asc()).all()
    form.course_id.choices = [(c.id, f"{c.code} — {c.title}") for c in courses]


@admin_bp.route("/examinations/create", methods=["GET", "POST"])
@role_required("admin")
def create_examination():
    form = ExaminationForm()
    _populate_course_choices(form)

    if not form.course_id.choices:
        flash("Create at least one course before creating an examination.", "warning")
        return redirect(url_for("admin.create_course"))

    if form.validate_on_submit():
        exam_code = form.exam_code.data.strip().upper()
        if Examination.query.filter_by(exam_code=exam_code).first() is not None:
            flash(f"Examination code '{exam_code}' already exists.", "danger")
            return render_template("admin/examination_form.html", form=form, mode="create")

        exam = Examination(
            exam_code=exam_code,
            title=form.title.data.strip(),
            course_id=form.course_id.data,
            exam_type=form.exam_type.data,
            description=(form.description.data or "").strip() or None,
            max_marks=form.max_marks.data,
            passing_marks=form.passing_marks.data,
            duration_minutes=form.duration_minutes.data,
            slot_creation_start=form.slot_creation_start.data,
            slot_creation_end=form.slot_creation_end.data,
            booking_start=form.booking_start.data,
            booking_end=form.booking_end.data,
            cancellation_deadline=form.cancellation_deadline.data,
            slot_creation_open=form.slot_creation_open.data,
            booking_open=form.booking_open.data,
            results_published=form.results_published.data,
            status=form.status.data,
            created_by_id=current_user.id,
        )
        db.session.add(exam)
        db.session.commit()
        flash(
            f"Examination {exam.exam_code} created. Configure rubrics and assign examiners below.",
            "success",
        )
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    return render_template("admin/examination_form.html", form=form, mode="create")


@admin_bp.route("/examinations/<int:exam_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_examination(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    form = ExaminationForm(obj=exam)
    _populate_course_choices(form)

    if form.validate_on_submit():
        new_code = form.exam_code.data.strip().upper()
        conflict = Examination.query.filter(
            Examination.exam_code == new_code, Examination.id != exam.id
        ).first()
        if conflict is not None:
            flash(f"Examination code '{new_code}' is already in use.", "danger")
            return render_template(
                "admin/examination_form.html", form=form, mode="edit", exam=exam
            )

        exam.exam_code = new_code
        exam.title = form.title.data.strip()
        exam.course_id = form.course_id.data
        exam.exam_type = form.exam_type.data
        exam.description = (form.description.data or "").strip() or None
        exam.max_marks = form.max_marks.data
        exam.passing_marks = form.passing_marks.data
        exam.duration_minutes = form.duration_minutes.data
        exam.slot_creation_start = form.slot_creation_start.data
        exam.slot_creation_end = form.slot_creation_end.data
        exam.booking_start = form.booking_start.data
        exam.booking_end = form.booking_end.data
        exam.cancellation_deadline = form.cancellation_deadline.data
        exam.slot_creation_open = form.slot_creation_open.data
        exam.booking_open = form.booking_open.data
        exam.results_published = form.results_published.data
        exam.status = form.status.data

        # Sync published state across existing evaluations of this examination.
        Evaluation.query.filter_by(examination_id=exam.id).update(
            {Evaluation.is_published: exam.results_published},
            synchronize_session=False,
        )

        db.session.commit()
        flash(f"Examination {exam.exam_code} updated.", "success")
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    return render_template("admin/examination_form.html", form=form, mode="edit", exam=exam)


@admin_bp.route("/examinations/<int:exam_id>")
@role_required("admin")
def examination_detail(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    rubric_form = RubricForm()
    assign_form = AssignExaminerForm()

    approved_examiners = (
        User.query.join(ExaminerProfile, User.id == ExaminerProfile.user_id)
        .filter(
            User.role == "examiner",
            User.is_active.is_(True),
            ExaminerProfile.approval_status == "approved",
        )
        .order_by(User.full_name.asc())
        .all()
    )
    assigned_ids = {a.examiner_id for a in exam.assignments if a.is_active}
    assign_form.examiner_id.choices = [
        (e.id, f"{e.full_name} ({e.examiner_profile.employee_id})")
        for e in approved_examiners
        if e.id not in assigned_ids
    ]

    return render_template(
        "admin/examination_detail.html",
        exam=exam,
        rubric_form=rubric_form,
        assign_form=assign_form,
        now=utc_now(),
    )


@admin_bp.route("/examinations/<int:exam_id>/toggle-slot-creation", methods=["POST"])
@role_required("admin")
def toggle_slot_creation(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    exam.slot_creation_open = not exam.slot_creation_open
    db.session.commit()
    state = "opened" if exam.slot_creation_open else "closed"
    flash(f"Examiner slot creation {state} for {exam.exam_code}.", "info")
    return redirect(url_for("admin.examination_detail", exam_id=exam.id))


@admin_bp.route("/examinations/<int:exam_id>/toggle-booking", methods=["POST"])
@role_required("admin")
def toggle_booking(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    exam.booking_open = not exam.booking_open
    db.session.commit()
    state = "opened" if exam.booking_open else "closed"
    flash(f"Student slot booking {state} for {exam.exam_code}.", "info")
    return redirect(url_for("admin.examination_detail", exam_id=exam.id))


@admin_bp.route("/examinations/<int:exam_id>/toggle-results", methods=["POST"])
@role_required("admin")
def toggle_results(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    exam.results_published = not exam.results_published
    Evaluation.query.filter_by(examination_id=exam.id).update(
        {Evaluation.is_published: exam.results_published},
        synchronize_session=False,
    )
    db.session.commit()
    state = "published" if exam.results_published else "hidden"
    flash(f"Examination results {state} for {exam.exam_code}.", "success")
    return redirect(url_for("admin.examination_detail", exam_id=exam.id))


@admin_bp.route("/examinations/<int:exam_id>/rubrics/add", methods=["POST"])
@role_required("admin")
def add_rubric(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    form = RubricForm()
    if form.validate_on_submit():
        rubric = ExaminationRubric(
            examination_id=exam.id,
            criterion_name=form.criterion_name.data.strip(),
            description=(form.description.data or "").strip() or None,
            max_marks=form.max_marks.data,
            display_order=form.display_order.data,
        )
        db.session.add(rubric)
        db.session.commit()
        flash(f"Rubric criterion '{rubric.criterion_name}' added.", "success")
    else:
        flash("Please provide valid rubric criterion details.", "danger")
    return redirect(url_for("admin.examination_detail", exam_id=exam.id))


@admin_bp.route("/examinations/<int:exam_id>/rubrics/<int:rubric_id>/delete", methods=["POST"])
@role_required("admin")
def delete_rubric(exam_id, rubric_id):
    rubric = db.get_or_404(ExaminationRubric, rubric_id)
    if rubric.examination_id != exam_id:
        flash("Rubric does not belong to this examination.", "danger")
        return redirect(url_for("admin.examination_detail", exam_id=exam_id))

    if Evaluation.query.filter_by(examination_id=exam_id).first() is not None:
        flash(
            "Cannot remove rubric criteria after evaluations have been recorded.",
            "danger",
        )
        return redirect(url_for("admin.examination_detail", exam_id=exam_id))

    db.session.delete(rubric)
    db.session.commit()
    flash("Rubric criterion removed.", "info")
    return redirect(url_for("admin.examination_detail", exam_id=exam_id))


@admin_bp.route("/examinations/<int:exam_id>/rubrics/<int:rubric_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_rubric(exam_id, rubric_id):
    exam = db.get_or_404(Examination, exam_id)
    rubric = db.get_or_404(ExaminationRubric, rubric_id)
    if rubric.examination_id != exam.id:
        flash("Rubric does not belong to this examination.", "danger")
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    if Evaluation.query.filter_by(examination_id=exam.id).first() is not None:
        flash(
            "Cannot modify rubric criteria after evaluations have been recorded.",
            "danger",
        )
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    form = RubricForm(obj=rubric)
    if form.validate_on_submit():
        rubric.criterion_name = form.criterion_name.data.strip()
        rubric.description = (form.description.data or "").strip() or None
        rubric.max_marks = form.max_marks.data
        rubric.display_order = form.display_order.data
        db.session.commit()
        flash(f"Rubric criterion '{rubric.criterion_name}' updated.", "success")
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    return render_template("admin/rubric_form.html", exam=exam, rubric=rubric, form=form)


@admin_bp.route("/examinations/<int:exam_id>/assign-examiner", methods=["POST"])
@role_required("admin")
def assign_examiner(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    examiner_id = request.form.get("examiner_id", type=int)
    examiner = db.session.get(User, examiner_id) if examiner_id else None

    if examiner is None or not examiner.is_approved_examiner:
        flash("Selected user is not an approved active examiner.", "danger")
        return redirect(url_for("admin.examination_detail", exam_id=exam.id))

    assignment = ExaminerAssignment.query.filter_by(
        examination_id=exam.id, examiner_id=examiner.id
    ).first()
    if assignment is None:
        assignment = ExaminerAssignment(
            examination_id=exam.id,
            examiner_id=examiner.id,
            assigned_by_id=current_user.id,
            is_active=True,
        )
        db.session.add(assignment)
    else:
        assignment.is_active = True
        assignment.assigned_by_id = current_user.id

    db.session.commit()
    flash(f"{examiner.full_name} assigned to {exam.exam_code}.", "success")
    return redirect(url_for("admin.examination_detail", exam_id=exam.id))


@admin_bp.route("/examinations/<int:exam_id>/unassign-examiner/<int:examiner_id>", methods=["POST"])
@role_required("admin")
def unassign_examiner(exam_id, examiner_id):
    assignment = ExaminerAssignment.query.filter_by(
        examination_id=exam_id, examiner_id=examiner_id, is_active=True
    ).first()
    if assignment is None:
        flash("Examiner assignment not found.", "warning")
        return redirect(url_for("admin.examination_detail", exam_id=exam_id))

    active_slot = ExaminationSlot.query.filter_by(
        examination_id=exam_id, examiner_id=examiner_id
    ).first()
    if active_slot is not None:
        flash(
            "Reassign this examiner's existing slots before removing their exam assignment.",
            "danger",
        )
        return redirect(url_for("admin.examination_detail", exam_id=exam_id))

    assignment.is_active = False
    db.session.commit()
    flash("Examiner assignment removed.", "info")
    return redirect(url_for("admin.examination_detail", exam_id=exam_id))


# ---------------------------------------------------------------------------
# Examiners, Students & Global Search
# ---------------------------------------------------------------------------


@admin_bp.route("/examiners")
@role_required("admin")
def examiners():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()

    query = User.query.join(ExaminerProfile, User.id == ExaminerProfile.user_id).filter(
        User.role == "examiner"
    )
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like_term),
                User.email.ilike(like_term),
                User.user_code.ilike(like_term),
                ExaminerProfile.employee_id.ilike(like_term),
                ExaminerProfile.department.ilike(like_term),
            )
        )
    if status:
        query = query.filter(ExaminerProfile.approval_status == status)

    examiner_list = query.order_by(User.created_at.desc()).all()
    return render_template(
        "admin/examiners.html", examiners=examiner_list, q=q, status=status
    )


@admin_bp.route("/examiners/<int:user_id>/approve", methods=["POST"])
@role_required("admin")
def approve_examiner(user_id):
    user = db.get_or_404(User, user_id)
    if user.role != "examiner" or user.examiner_profile is None:
        flash("Examiner profile not found.", "danger")
        return redirect(url_for("admin.examiners"))

    user.is_active = True
    user.examiner_profile.approval_status = "approved"
    user.examiner_profile.approved_by_id = current_user.id
    user.examiner_profile.approved_at = utc_now()
    db.session.commit()
    flash(f"Examiner {user.full_name} approved and activated.", "success")
    return redirect(url_for("admin.examiners"))


@admin_bp.route("/examiners/<int:user_id>/deactivate", methods=["POST"])
@role_required("admin")
def deactivate_examiner(user_id):
    user = db.get_or_404(User, user_id)
    if user.role != "examiner" or user.examiner_profile is None:
        flash("Examiner profile not found.", "danger")
        return redirect(url_for("admin.examiners"))

    user.is_active = False
    user.examiner_profile.approval_status = "deactivated"
    db.session.commit()
    flash(f"Examiner {user.full_name} has been deactivated.", "warning")
    return redirect(url_for("admin.examiners"))


@admin_bp.route("/students")
@role_required("admin")
def students():
    q = request.args.get("q", "").strip()
    query = User.query.join(StudentProfile, User.id == StudentProfile.user_id).filter(
        User.role == "student"
    )
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like_term),
                User.email.ilike(like_term),
                User.user_code.ilike(like_term),
                StudentProfile.roll_number.ilike(like_term),
                StudentProfile.department.ilike(like_term),
            )
        )
    student_list = query.order_by(User.created_at.desc()).all()
    return render_template("admin/students.html", students=student_list, q=q)


@admin_bp.route("/search")
@role_required("admin")
def search():
    q = request.args.get("q", "").strip()
    students_found = []
    examiners_found = []
    exams_found = []

    if q:
        like_term = f"%{q}%"
        numeric_id = int(q) if q.isdigit() else None
        student_filters = [
            User.full_name.ilike(like_term),
            User.user_code.ilike(like_term),
            User.email.ilike(like_term),
            StudentProfile.roll_number.ilike(like_term),
        ]
        examiner_filters = [
            User.full_name.ilike(like_term),
            User.user_code.ilike(like_term),
            User.email.ilike(like_term),
            ExaminerProfile.employee_id.ilike(like_term),
        ]
        exam_filters = [
            Examination.title.ilike(like_term),
            Examination.exam_code.ilike(like_term),
        ]
        if numeric_id is not None:
            student_filters.append(User.id == numeric_id)
            examiner_filters.append(User.id == numeric_id)
            exam_filters.append(Examination.id == numeric_id)

        students_found = (
            User.query.join(StudentProfile, User.id == StudentProfile.user_id)
            .filter(User.role == "student", or_(*student_filters))
            .all()
        )
        examiners_found = (
            User.query.join(ExaminerProfile, User.id == ExaminerProfile.user_id)
            .filter(User.role == "examiner", or_(*examiner_filters))
            .all()
        )
        exams_found = Examination.query.filter(or_(*exam_filters)).all()

    return render_template(
        "admin/search.html",
        q=q,
        students_found=students_found,
        examiners_found=examiners_found,
        exams_found=exams_found,
    )


# ---------------------------------------------------------------------------
# Slots, Bookings, Rescheduling, Reassignment & Historical Data
# ---------------------------------------------------------------------------


@admin_bp.route("/slots")
@role_required("admin")
def slots():
    exam_id = request.args.get("exam_id", type=int)
    query = ExaminationSlot.query
    if exam_id:
        query = query.filter_by(examination_id=exam_id)
    slot_list = query.order_by(
        ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc()
    ).all()
    exams = Examination.query.order_by(Examination.exam_code.asc()).all()
    return render_template(
        "admin/slots.html", slots=slot_list, exams=exams, selected_exam_id=exam_id
    )


@admin_bp.route("/slots/<int:slot_id>/reassign", methods=["GET", "POST"])
@role_required("admin")
def reassign_slot(slot_id):
    slot = db.get_or_404(ExaminationSlot, slot_id)
    form = ReassignSlotExaminerForm()

    approved_examiners = (
        User.query.join(ExaminerProfile, User.id == ExaminerProfile.user_id)
        .filter(
            User.role == "examiner",
            User.is_active.is_(True),
            ExaminerProfile.approval_status == "approved",
            User.id != slot.examiner_id,
        )
        .order_by(User.full_name.asc())
        .all()
    )
    form.new_examiner_id.choices = [
        (e.id, f"{e.full_name} ({e.examiner_profile.employee_id})")
        for e in approved_examiners
    ]

    if form.validate_on_submit():
        try:
            reassign_slot_examiner(
                current_user,
                slot.id,
                form.new_examiner_id.data,
                form.reason.data,
            )
            flash(f"Slot {slot.slot_code} reassigned successfully.", "success")
            return redirect(url_for("admin.slots"))
        except BusinessRuleError as exc:
            flash(str(exc), "danger")

    return render_template("admin/reassign_slot.html", slot=slot, form=form)


@admin_bp.route("/bookings")
@role_required("admin")
def bookings():
    status = request.args.get("status", "").strip()
    q = request.args.get("q", "").strip()

    query = Booking.query.join(User, Booking.student_id == User.id).join(
        Examination, Booking.examination_id == Examination.id
    )
    if status:
        query = query.filter(Booking.status == status)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            or_(
                Booking.booking_reference.ilike(like_term),
                User.full_name.ilike(like_term),
                User.user_code.ilike(like_term),
                Examination.exam_code.ilike(like_term),
                Examination.title.ilike(like_term),
            )
        )

    booking_list = query.order_by(Booking.booked_at.desc()).all()
    return render_template(
        "admin/bookings.html", bookings=booking_list, status=status, q=q
    )


@admin_bp.route("/bookings/<int:booking_id>/reschedule", methods=["GET", "POST"])
@role_required("admin")
def reschedule_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.status not in ("BOOKED", "RESCHEDULED") or booking.evaluation is not None:
        flash("Only active unevaluated bookings can be rescheduled.", "danger")
        return redirect(url_for("admin.bookings"))
    form = RescheduleBookingForm()

    candidate_slots = (
        ExaminationSlot.query.filter(
            ExaminationSlot.examination_id == booking.examination_id,
            ExaminationSlot.id != booking.slot_id,
            ExaminationSlot.status == "OPEN",
            ExaminationSlot.available_seats > 0,
        )
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    form.new_slot_id.choices = [
        (
            s.id,
            f"{s.slot_code} | {s.slot_date} {s.start_time.strftime('%H:%M')}-{s.end_time.strftime('%H:%M')} | {s.examiner.full_name} ({s.available_seats} seats)",
        )
        for s in candidate_slots
    ]

    if form.validate_on_submit():
        try:
            reschedule_booking_by_admin(
                current_user,
                booking.id,
                form.new_slot_id.data,
                form.reschedule_notes.data,
            )
            flash(
                f"Booking {booking.booking_reference} rescheduled successfully.",
                "success",
            )
            return redirect(url_for("admin.bookings"))
        except BusinessRuleError as exc:
            flash(str(exc), "danger")

    return render_template(
        "admin/reschedule_booking.html",
        booking=booking,
        form=form,
        has_candidates=bool(candidate_slots),
    )


@admin_bp.route("/history")
@role_required("admin")
def history():
    archived_or_completed = (
        Examination.query.filter(Examination.status.in_(["Completed", "Archived"]))
        .order_by(Examination.updated_at.desc())
        .all()
    )
    cancelled_bookings = (
        Booking.query.filter_by(status="CANCELLED")
        .order_by(Booking.cancelled_at.desc())
        .all()
    )
    evaluations = (
        Evaluation.query.order_by(Evaluation.evaluated_at.desc()).limit(30).all()
    )
    audit_logs = (
        BookingAuditLog.query.order_by(BookingAuditLog.created_at.desc()).limit(40).all()
    )
    return render_template(
        "admin/history.html",
        historical_exams=archived_or_completed,
        cancelled_bookings=cancelled_bookings,
        evaluations=evaluations,
        audit_logs=audit_logs,
    )
