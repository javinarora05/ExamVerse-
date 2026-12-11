import uuid

from extensions import db
from models import (
    BookingAuditLog,
    Examination,
    ExaminationSlot,
    ExaminerAssignment,
    User,
    utc_now,
)
from services.booking_service import BusinessRuleError


def _generate_slot_code():
    return f"SLT-{uuid.uuid4().hex[:6].upper()}"


def create_slot_for_examiner(
    examiner_user,
    examination_id,
    slot_date,
    start_time,
    end_time,
    venue,
    max_capacity,
):
    """Create a new examination slot for an approved, assigned examiner inside the slot creation window."""
    if not examiner_user.is_approved_examiner:
        raise BusinessRuleError("Only approved examiners can create examination slots.")

    exam = db.session.get(Examination, examination_id)
    if exam is None:
        raise BusinessRuleError("Examination not found.")

    assignment = ExaminerAssignment.query.filter_by(
        examination_id=exam.id,
        examiner_id=examiner_user.id,
        is_active=True,
    ).first()
    if assignment is None:
        raise BusinessRuleError("You are not assigned to conduct this examination.")

    if not exam.can_create_slots():
        raise BusinessRuleError(
            "Slot creation is currently closed or outside the permitted slot creation period."
        )

    if start_time >= end_time:
        raise BusinessRuleError("End time must be strictly after start time.")

    if max_capacity < 1:
        raise BusinessRuleError("Maximum capacity must be at least 1.")

    slot = ExaminationSlot(
        slot_code=_generate_slot_code(),
        examination_id=exam.id,
        examiner_id=examiner_user.id,
        slot_date=slot_date,
        start_time=start_time,
        end_time=end_time,
        venue=venue.strip(),
        max_capacity=max_capacity,
        available_seats=max_capacity,
        status="OPEN",
    )
    db.session.add(slot)
    db.session.commit()
    return slot


def ensure_slot_mutable_by_examiner(examiner_user, slot):
    """Validate ownership and that student booking has not yet started or occurred."""
    if slot.examiner_id != examiner_user.id:
        raise BusinessRuleError("You can only modify your own examination slots.")

    if slot.has_active_bookings:
        raise BusinessRuleError(
            "This slot already has student bookings and cannot be edited or deleted."
        )

    now = utc_now()
    exam = slot.examination
    if exam.booking_open and now >= exam.booking_start:
        raise BusinessRuleError(
            "Slots cannot be edited or deleted after student booking has begun."
        )


def update_slot_for_examiner(
    examiner_user,
    slot_id,
    slot_date,
    start_time,
    end_time,
    venue,
    max_capacity,
):
    """Update slot timing, venue, or capacity prior to student booking start."""
    slot = db.session.get(ExaminationSlot, slot_id)
    if slot is None:
        raise BusinessRuleError("Examination slot not found.")

    ensure_slot_mutable_by_examiner(examiner_user, slot)

    if start_time >= end_time:
        raise BusinessRuleError("End time must be strictly after start time.")
    if max_capacity < 1:
        raise BusinessRuleError("Capacity must be at least 1.")

    slot.slot_date = slot_date
    slot.start_time = start_time
    slot.end_time = end_time
    slot.venue = venue.strip()
    slot.max_capacity = max_capacity
    slot.available_seats = max_capacity
    slot.sync_status_from_seats()

    db.session.commit()
    return slot


def delete_slot_for_examiner(examiner_user, slot_id):
    """Delete an unbooked slot before student booking begins."""
    slot = db.session.get(ExaminationSlot, slot_id)
    if slot is None:
        raise BusinessRuleError("Examination slot not found.")

    ensure_slot_mutable_by_examiner(examiner_user, slot)

    db.session.delete(slot)
    db.session.commit()


def reassign_slot_examiner(admin_user, slot_id, new_examiner_id, reason):
    """Reassign an examination slot to another approved examiner in exceptional situations."""
    if not admin_user.is_admin:
        raise BusinessRuleError("Only administrators can reassign examiners.")

    slot = db.session.get(ExaminationSlot, slot_id)
    if slot is None:
        raise BusinessRuleError("Examination slot not found.")

    new_examiner = db.session.get(User, new_examiner_id)
    if new_examiner is None or not new_examiner.is_approved_examiner:
        raise BusinessRuleError("Replacement examiner must be an approved active examiner.")

    if slot.examiner_id == new_examiner.id:
        raise BusinessRuleError("The selected examiner is already assigned to this slot.")

    old_examiner_name = slot.examiner.full_name if slot.examiner else "Previous Examiner"

    # Ensure replacement examiner is also registered in ExaminerAssignment for this exam.
    assignment = ExaminerAssignment.query.filter_by(
        examination_id=slot.examination_id,
        examiner_id=new_examiner.id,
    ).first()
    if assignment is None:
        db.session.add(
            ExaminerAssignment(
                examination_id=slot.examination_id,
                examiner_id=new_examiner.id,
                assigned_by_id=admin_user.id,
                is_active=True,
            )
        )
    else:
        assignment.is_active = True

    slot.examiner_id = new_examiner.id

    for booking in slot.bookings:
        if booking.status != "CANCELLED":
            db.session.add(
                BookingAuditLog(
                    booking_id=booking.id,
                    actor_id=admin_user.id,
                    action="EXAMINER_REASSIGNED",
                    details=(
                        f"Slot {slot.slot_code} reassigned from {old_examiner_name} "
                        f"to {new_examiner.full_name}. Reason: {reason.strip()}"
                    ),
                )
            )

    db.session.commit()
    return slot
