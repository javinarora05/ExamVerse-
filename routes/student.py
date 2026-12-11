from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_

from extensions import db
from forms import CancelBookingForm, StudentProfileForm
from models import (
    Booking,
    Course,
    Evaluation,
    Examination,
    ExaminationSlot,
    utc_now,
)
from services import (
    BusinessRuleError,
    book_slot_for_student,
    cancel_booking_for_student,
    role_required,
)

student_bp = Blueprint("student", __name__, url_prefix="/student")


@student_bp.route("/dashboard")
@role_required("student")
def dashboard():
    now = utc_now()
    active_exams = (
        Examination.query.filter_by(status="Active")
        .order_by(Examination.booking_end.asc())
        .all()
    )
    available_slots_count = ExaminationSlot.query.filter(
        ExaminationSlot.status == "OPEN",
        ExaminationSlot.available_seats > 0,
    ).count()

    my_bookings = (
        Booking.query.filter_by(student_id=current_user.id)
        .order_by(Booking.booked_at.desc())
        .all()
    )
    upcoming_bookings = [
        b for b in my_bookings if b.status in ("BOOKED", "RESCHEDULED")
    ]
    published_results = (
        Evaluation.query.filter_by(student_id=current_user.id, is_published=True)
        .order_by(Evaluation.evaluated_at.desc())
        .all()
    )

    stats = {
        "available_examinations": len(active_exams),
        "available_slots": available_slots_count,
        "upcoming_examinations": len(upcoming_bookings),
        "booked_slots": len([b for b in my_bookings if b.status != "CANCELLED"]),
        "published_results": len(published_results),
    }

    return render_template(
        "student/dashboard.html",
        stats=stats,
        active_exams=active_exams[:4],
        upcoming_bookings=upcoming_bookings[:5],
        published_results=published_results[:4],
        now=now,
    )


@student_bp.route("/profile", methods=["GET", "POST"])
@role_required("student")
def profile():
    profile_obj = current_user.student_profile
    form = StudentProfileForm(
        full_name=current_user.full_name,
        department=profile_obj.department if profile_obj else "Computer Science",
        semester=profile_obj.semester if profile_obj else 1,
        phone=profile_obj.phone if profile_obj else "",
        bio=profile_obj.bio if profile_obj else "",
    )
    if form.validate_on_submit():
        current_user.full_name = form.full_name.data.strip()
        if profile_obj is not None:
            profile_obj.department = form.department.data
            profile_obj.semester = form.semester.data
            profile_obj.phone = (form.phone.data or "").strip() or None
            profile_obj.bio = (form.bio.data or "").strip() or None
        db.session.commit()
        flash("Your student profile has been updated.", "success")
        return redirect(url_for("student.profile"))

    return render_template("student/profile.html", form=form, profile=profile_obj)


@student_bp.route("/examinations")
@role_required("student")
def examinations():
    q = request.args.get("q", "").strip()
    exam_type = request.args.get("exam_type", "").strip()
    course_id = request.args.get("course_id", type=int)

    query = Examination.query.join(Course).filter(Examination.status.in_(["Active", "Completed"]))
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
    if course_id:
        query = query.filter(Examination.course_id == course_id)

    exams = query.order_by(Examination.status.asc(), Examination.booking_end.asc()).all()
    courses = Course.query.filter_by(is_active=True).order_by(Course.code.asc()).all()

    booked_exam_ids = {
        b.examination_id
        for b in Booking.query.filter(
            Booking.student_id == current_user.id,
            Booking.status != "CANCELLED",
        ).all()
    }

    return render_template(
        "student/examinations.html",
        examinations=exams,
        courses=courses,
        booked_exam_ids=booked_exam_ids,
        q=q,
        exam_type=exam_type,
        course_id=course_id,
        now=utc_now(),
    )


@student_bp.route("/examinations/<int:exam_id>")
@role_required("student")
def examination_detail(exam_id):
    exam = db.get_or_404(Examination, exam_id)
    now = utc_now()

    active_booking = Booking.query.filter(
        Booking.student_id == current_user.id,
        Booking.examination_id == exam.id,
        Booking.status != "CANCELLED",
    ).first()

    slots = (
        ExaminationSlot.query.filter_by(examination_id=exam.id)
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    cancel_form = CancelBookingForm()

    return render_template(
        "student/examination_detail.html",
        exam=exam,
        slots=slots,
        active_booking=active_booking,
        cancel_form=cancel_form,
        now=now,
    )


@student_bp.route("/slots/<int:slot_id>/book", methods=["POST"])
@role_required("student")
def book_slot(slot_id):
    slot = db.get_or_404(ExaminationSlot, slot_id)
    try:
        booking = book_slot_for_student(current_user, slot.id)
        flash(
            f"Slot confirmed! Reference {booking.booking_reference} for {slot.slot_code}.",
            "success",
        )
        return redirect(url_for("student.bookings"))
    except BusinessRuleError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("student.examination_detail", exam_id=slot.examination_id))


@student_bp.route("/bookings")
@role_required("student")
def bookings():
    now = utc_now()
    all_bookings = (
        Booking.query.filter_by(student_id=current_user.id)
        .order_by(Booking.booked_at.desc())
        .all()
    )
    active_bookings = [b for b in all_bookings if b.status != "CANCELLED"]
    cancelled_bookings = [b for b in all_bookings if b.status == "CANCELLED"]
    cancel_form = CancelBookingForm()
    return render_template(
        "student/bookings.html",
        active_bookings=active_bookings,
        cancelled_bookings=cancelled_bookings,
        cancel_form=cancel_form,
        now=now,
    )


@student_bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@role_required("student")
def cancel_booking(booking_id):
    form = CancelBookingForm()
    reason = form.cancellation_reason.data if form.validate_on_submit() else request.form.get("cancellation_reason")
    try:
        booking = cancel_booking_for_student(current_user, booking_id, reason=reason)
        flash(
            f"Booking {booking.booking_reference} cancelled. Historical record preserved.",
            "info",
        )
    except BusinessRuleError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("student.bookings"))


@student_bp.route("/schedule")
@role_required("student")
def schedule():
    upcoming = (
        Booking.query.join(ExaminationSlot, Booking.slot_id == ExaminationSlot.id)
        .filter(
            Booking.student_id == current_user.id,
            Booking.status.in_(["BOOKED", "RESCHEDULED"]),
        )
        .order_by(ExaminationSlot.slot_date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    return render_template("student/schedule.html", upcoming=upcoming)


@student_bp.route("/results")
@role_required("student")
def results():
    published = (
        Evaluation.query.filter_by(student_id=current_user.id, is_published=True)
        .order_by(Evaluation.evaluated_at.desc())
        .all()
    )
    pending_evals = (
        Booking.query.filter(
            Booking.student_id == current_user.id,
            Booking.status.in_(["BOOKED", "RESCHEDULED", "COMPLETED"]),
        )
        .order_by(Booking.booked_at.desc())
        .all()
    )
    pending_evals = [
        b
        for b in pending_evals
        if b.evaluation is None or not b.evaluation.is_published
    ]
    return render_template(
        "student/results.html",
        published=published,
        pending_evals=pending_evals,
    )


@student_bp.route("/results/<int:evaluation_id>/scorecard")
@role_required("student")
def scorecard(evaluation_id):
    evaluation = db.get_or_404(Evaluation, evaluation_id)
    if evaluation.student_id != current_user.id or not evaluation.is_published:
        flash("Scorecard is not available.", "danger")
        return redirect(url_for("student.results"))
    return render_template("student/scorecard.html", evaluation=evaluation)
