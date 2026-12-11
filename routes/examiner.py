from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from extensions import db
from forms import EvaluationHeaderForm, ExaminationSlotForm
from models import (
    Booking,
    Evaluation,
    Examination,
    ExaminationSlot,
    ExaminerAssignment,
    utc_now,
)
from services import (
    BusinessRuleError,
    approved_examiner_required,
    create_slot_for_examiner,
    delete_slot_for_examiner,
    ensure_slot_mutable_by_examiner,
    role_required,
    submit_evaluation,
    update_slot_for_examiner,
)

examiner_bp = Blueprint("examiner", __name__, url_prefix="/examiner")


@examiner_bp.route("/dashboard")
@role_required("examiner")
def dashboard():
    assigned_exams = (
        Examination.query.join(
            ExaminerAssignment, Examination.id == ExaminerAssignment.examination_id
        )
        .filter(
            ExaminerAssignment.examiner_id == current_user.id,
            ExaminerAssignment.is_active.is_(True),
        )
        .order_by(Examination.created_at.desc())
        .all()
    )

    my_slots = (
        ExaminationSlot.query.filter_by(examiner_id=current_user.id)
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )

    active_bookings = (
        Booking.query.join(ExaminationSlot, Booking.slot_id == ExaminationSlot.id)
        .filter(
            ExaminationSlot.examiner_id == current_user.id,
            Booking.status.in_(["BOOKED", "RESCHEDULED", "COMPLETED"]),
        )
        .all()
    )
    pending_evaluations = [
        b
        for b in active_bookings
        if b.status in ("BOOKED", "RESCHEDULED") and b.evaluation is None
    ]

    stats = {
        "assigned_examinations": len(assigned_exams),
        "created_slots": len(my_slots),
        "total_students_booked": len(active_bookings),
        "pending_evaluations": len(pending_evaluations),
    }

    return render_template(
        "examiner/dashboard.html",
        stats=stats,
        assigned_exams=assigned_exams,
        my_slots=my_slots[:6],
        pending_evaluations=pending_evaluations[:6],
        now=utc_now(),
    )


@examiner_bp.route("/examinations")
@role_required("examiner")
def examinations():
    assigned_exams = (
        Examination.query.join(
            ExaminerAssignment, Examination.id == ExaminerAssignment.examination_id
        )
        .filter(
            ExaminerAssignment.examiner_id == current_user.id,
            ExaminerAssignment.is_active.is_(True),
        )
        .order_by(Examination.created_at.desc())
        .all()
    )
    return render_template(
        "examiner/examinations.html", assigned_exams=assigned_exams, now=utc_now()
    )


@examiner_bp.route("/slots")
@role_required("examiner")
def slots():
    my_slots = (
        ExaminationSlot.query.filter_by(examiner_id=current_user.id)
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    return render_template("examiner/slots.html", slots=my_slots, now=utc_now())


def _assigned_exam_choices(examiner_id):
    exams = (
        Examination.query.join(
            ExaminerAssignment, Examination.id == ExaminerAssignment.examination_id
        )
        .filter(
            ExaminerAssignment.examiner_id == examiner_id,
            ExaminerAssignment.is_active.is_(True),
        )
        .order_by(Examination.exam_code.asc())
        .all()
    )
    return [(e.id, f"{e.exam_code} — {e.title} ({e.exam_type})") for e in exams]


@examiner_bp.route("/slots/create", methods=["GET", "POST"])
@approved_examiner_required
def create_slot():
    form = ExaminationSlotForm()
    form.examination_id.choices = _assigned_exam_choices(current_user.id)

    if not form.examination_id.choices:
        flash("You do not have any assigned examinations yet.", "warning")
        return redirect(url_for("examiner.dashboard"))

    if form.validate_on_submit():
        try:
            slot = create_slot_for_examiner(
                current_user,
                form.examination_id.data,
                form.slot_date.data,
                form.start_time.data,
                form.end_time.data,
                form.venue.data,
                form.max_capacity.data,
            )
            flash(f"Examination slot {slot.slot_code} created successfully.", "success")
            return redirect(url_for("examiner.slots"))
        except BusinessRuleError as exc:
            flash(str(exc), "danger")

    return render_template("examiner/slot_form.html", form=form, mode="create")


@examiner_bp.route("/slots/<int:slot_id>/edit", methods=["GET", "POST"])
@approved_examiner_required
def edit_slot(slot_id):
    slot = db.get_or_404(ExaminationSlot, slot_id)
    try:
        ensure_slot_mutable_by_examiner(current_user, slot)
    except BusinessRuleError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("examiner.slots"))

    form = ExaminationSlotForm(obj=slot)
    form.examination_id.choices = [(slot.examination_id, f"{slot.examination.exam_code} — {slot.examination.title}")]

    if form.validate_on_submit():
        try:
            update_slot_for_examiner(
                current_user,
                slot.id,
                form.slot_date.data,
                form.start_time.data,
                form.end_time.data,
                form.venue.data,
                form.max_capacity.data,
            )
            flash(f"Slot {slot.slot_code} updated.", "success")
            return redirect(url_for("examiner.slots"))
        except BusinessRuleError as exc:
            flash(str(exc), "danger")

    return render_template("examiner/slot_form.html", form=form, mode="edit", slot=slot)


@examiner_bp.route("/slots/<int:slot_id>/delete", methods=["POST"])
@approved_examiner_required
def delete_slot(slot_id):
    try:
        delete_slot_for_examiner(current_user, slot_id)
        flash("Examination slot deleted.", "info")
    except BusinessRuleError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("examiner.slots"))


@examiner_bp.route("/slots/<int:slot_id>/students")
@approved_examiner_required
def slot_students(slot_id):
    slot = db.get_or_404(ExaminationSlot, slot_id)
    if slot.examiner_id != current_user.id:
        flash("Access denied: you can only view students in your own slots.", "danger")
        return redirect(url_for("examiner.slots"))

    bookings = (
        Booking.query.filter(
            Booking.slot_id == slot.id,
            Booking.status != "CANCELLED",
        )
        .order_by(Booking.booked_at.asc())
        .all()
    )
    return render_template("examiner/slot_students.html", slot=slot, bookings=bookings)


@examiner_bp.route("/evaluate/<int:booking_id>", methods=["GET", "POST"])
@approved_examiner_required
def evaluate_student(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.slot.examiner_id != current_user.id:
        flash(
            "Unauthorized: you cannot evaluate a student who is not booked into your assigned slot.",
            "danger",
        )
        return redirect(url_for("examiner.dashboard"))

    if booking.status == "CANCELLED":
        flash("Cancelled bookings cannot be evaluated.", "danger")
        return redirect(url_for("examiner.slot_students", slot_id=booking.slot_id))

    if booking.evaluation is not None:
        flash("This booking has already been evaluated.", "info")
        return redirect(url_for("examiner.evaluations"))

    form = EvaluationHeaderForm()
    rubrics = list(booking.examination.rubrics)

    if form.validate_on_submit():
        criterion_inputs = {}
        direct_score = None
        parse_error = None

        if rubrics:
            for rubric in rubrics:
                raw_score = request.form.get(f"rubric_score_{rubric.id}")
                raw_comment = request.form.get(f"rubric_comment_{rubric.id}", "")
                try:
                    score_val = float(raw_score)
                except (TypeError, ValueError):
                    parse_error = f"Enter a valid numeric score for '{rubric.criterion_name}'."
                    break
                criterion_inputs[rubric.id] = (score_val, raw_comment)
        else:
            raw_direct = request.form.get("direct_score")
            try:
                direct_score = float(raw_direct)
            except (TypeError, ValueError):
                parse_error = "Enter a valid numeric score."

        if parse_error:
            flash(parse_error, "danger")
        else:
            try:
                submit_evaluation(
                    current_user,
                    booking.id,
                    criterion_inputs,
                    form.remarks.data,
                    direct_score=direct_score,
                )
                flash(
                    f"Evaluation recorded for {booking.student.full_name}.",
                    "success",
                )
                return redirect(url_for("examiner.evaluations"))
            except BusinessRuleError as exc:
                flash(str(exc), "danger")

    return render_template(
        "examiner/evaluate.html",
        booking=booking,
        rubrics=rubrics,
        form=form,
    )


@examiner_bp.route("/evaluations")
@approved_examiner_required
def evaluations():
    submitted = (
        Evaluation.query.filter_by(examiner_id=current_user.id)
        .order_by(Evaluation.evaluated_at.desc())
        .all()
    )
    pending = (
        Booking.query.join(ExaminationSlot, Booking.slot_id == ExaminationSlot.id)
        .filter(
            ExaminationSlot.examiner_id == current_user.id,
            Booking.status.in_(["BOOKED", "RESCHEDULED"]),
        )
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    pending = [b for b in pending if b.evaluation is None]
    return render_template(
        "examiner/evaluations.html",
        submitted=submitted,
        pending=pending,
    )
