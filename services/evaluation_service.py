from extensions import db
from models import (
    Booking,
    BookingAuditLog,
    Evaluation,
    EvaluationCriterionScore,
    utc_now,
)
from services.booking_service import BusinessRuleError


def compute_grade(total_marks, max_marks, passing_marks):
    """Calculate standard academic letter grade from earned marks."""
    if max_marks <= 0:
        return "N/A"
    if total_marks < passing_marks:
        return "F"
    pct = (total_marks / max_marks) * 100.0
    if pct >= 90:
        return "A+"
    if pct >= 80:
        return "A"
    if pct >= 70:
        return "B+"
    if pct >= 60:
        return "B"
    if pct >= 50:
        return "C"
    return "D"


def submit_evaluation(examiner_user, booking_id, criterion_inputs, remarks, direct_score=None):
    """
    Record rubric-based evaluation for a booked student.

    Strictly verifies that the examiner owns the slot into which the student is booked,
    the booking is active/eligible, and no prior evaluation exists.
    """
    if not examiner_user.is_approved_examiner:
        raise BusinessRuleError("Only approved examiners can submit evaluations.")

    booking = db.session.get(Booking, booking_id)
    if booking is None:
        raise BusinessRuleError("Booking record not found.")

    if booking.slot.examiner_id != examiner_user.id:
        raise BusinessRuleError(
            "Access denied: you can only evaluate students booked into your own slots."
        )

    if booking.status not in ("BOOKED", "RESCHEDULED"):
        raise BusinessRuleError(
            "Only active booked or rescheduled sessions can be evaluated."
        )

    if booking.evaluation is not None:
        raise BusinessRuleError("An evaluation has already been submitted for this booking.")

    exam = booking.examination
    rubrics = list(exam.rubrics)

    if rubrics:
        total_marks = 0.0
        max_marks = float(sum(r.max_marks for r in rubrics))
        parsed_scores = []

        for rubric in rubrics:
            raw_entry = criterion_inputs.get(rubric.id)
            if raw_entry is None:
                raise BusinessRuleError(f"Missing score for rubric criterion '{rubric.criterion_name}'.")
            score_val, comment_val = raw_entry
            if score_val < 0 or score_val > rubric.max_marks:
                raise BusinessRuleError(
                    f"Score for '{rubric.criterion_name}' must be between 0 and {rubric.max_marks}."
                )
            total_marks += float(score_val)
            parsed_scores.append((rubric, float(score_val), (comment_val or "").strip()))
    else:
        if direct_score is None or direct_score < 0 or direct_score > exam.max_marks:
            raise BusinessRuleError(
                f"Score must be between 0 and {exam.max_marks}."
            )
        total_marks = float(direct_score)
        max_marks = float(exam.max_marks)
        parsed_scores = []

    scaled_passing = exam.passing_marks
    if max_marks != exam.max_marks and exam.max_marks > 0:
        scaled_passing = (exam.passing_marks / exam.max_marks) * max_marks

    grade = compute_grade(total_marks, max_marks, scaled_passing)

    evaluation = Evaluation(
        booking_id=booking.id,
        examination_id=exam.id,
        slot_id=booking.slot_id,
        student_id=booking.student_id,
        examiner_id=examiner_user.id,
        total_marks=round(total_marks, 2),
        max_marks=round(max_marks, 2),
        grade=grade,
        remarks=remarks.strip(),
        is_published=exam.results_published,
        evaluated_at=utc_now(),
    )
    db.session.add(evaluation)
    db.session.flush()

    for rubric, score_val, comment_val in parsed_scores:
        db.session.add(
            EvaluationCriterionScore(
                evaluation_id=evaluation.id,
                rubric_id=rubric.id,
                marks_awarded=score_val,
                comment=comment_val or None,
            )
        )

    booking.status = "COMPLETED"
    db.session.add(
        BookingAuditLog(
            booking_id=booking.id,
            actor_id=examiner_user.id,
            action="EVALUATED",
            details=f"Evaluated with {evaluation.total_marks}/{evaluation.max_marks} (Grade {grade}).",
        )
    )
    db.session.commit()
    return evaluation
