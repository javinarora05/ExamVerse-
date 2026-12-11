import uuid

from sqlalchemy import case
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import Booking, BookingAuditLog, ExaminationSlot, utc_now


class BusinessRuleError(Exception):
    """Domain exception raised when a mandatory business rule is violated."""


def _generate_booking_reference():
    return f"BKG-{utc_now().strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"


def book_slot_for_student(student_user, slot_id):
    """
    Atomically reserve a seat in an examination slot for a student.

    Enforces:
    - Student role & active account
    - Active examination within configured booking window
    - No duplicate active booking for the same examination
    - Atomic capacity decrement and automatic OPEN -> FULL transition
    """
    if not student_user.is_student or not student_user.is_active:
        raise BusinessRuleError("Only active student accounts can book examination slots.")

    slot = db.session.get(ExaminationSlot, slot_id)
    if slot is None:
        raise BusinessRuleError("Examination slot not found.")

    exam = slot.examination
    now = utc_now()

    if not exam.can_book_slots(now):
        raise BusinessRuleError(
            "Booking is currently closed or outside the configured booking period."
        )

    if slot.status in ("CLOSED", "CANCELLED"):
        raise BusinessRuleError("This examination slot is closed and unavailable.")

    existing_active = Booking.query.filter(
        Booking.student_id == student_user.id,
        Booking.examination_id == exam.id,
        Booking.status != "CANCELLED",
    ).first()
    if existing_active is not None:
        raise BusinessRuleError(
            "You already hold an active booking for this examination."
        )

    # Atomic SQL update ensures concurrent requests cannot overbook the last seat.
    updated_rows = (
        db.session.query(ExaminationSlot)
        .filter(
            ExaminationSlot.id == slot.id,
            ExaminationSlot.available_seats > 0,
            ExaminationSlot.status == "OPEN",
        )
        .update(
            {
                ExaminationSlot.available_seats: ExaminationSlot.available_seats - 1,
                ExaminationSlot.status: case(
                    (ExaminationSlot.available_seats - 1 == 0, "FULL"),
                    else_="OPEN",
                ),
            },
            synchronize_session=False,
        )
    )

    if updated_rows == 0:
        db.session.rollback()
        raise BusinessRuleError("This examination slot has reached full capacity.")

    booking = Booking(
        booking_reference=_generate_booking_reference(),
        student_id=student_user.id,
        examination_id=exam.id,
        slot_id=slot.id,
        status="BOOKED",
        booked_at=now,
    )
    db.session.add(booking)

    try:
        db.session.flush()
        db.session.add(
            BookingAuditLog(
                booking_id=booking.id,
                actor_id=student_user.id,
                action="BOOKED",
                details=f"Reserved seat in slot {slot.slot_code} ({slot.venue}).",
            )
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise BusinessRuleError(
            "Duplicate booking detected: you already booked this examination."
        )

    return booking


def cancel_booking_for_student(student_user, booking_id, reason=None):
    """
    Cancel a student's active booking before the cancellation deadline while preserving history.
    """
    booking = db.session.get(Booking, booking_id)
    if booking is None:
        raise BusinessRuleError("Booking record not found.")

    if booking.student_id != student_user.id:
        raise BusinessRuleError("You are not authorized to cancel another student's booking.")

    if booking.status == "CANCELLED":
        raise BusinessRuleError("This booking has already been cancelled.")

    if booking.status == "COMPLETED" or booking.evaluation is not None:
        raise BusinessRuleError("Evaluated or completed bookings cannot be cancelled.")

    now = utc_now()
    if not booking.examination.can_cancel_booking(now):
        raise BusinessRuleError("The cancellation deadline for this examination has passed.")

    # Restore seat atomically and reopen slot if it was FULL.
    db.session.query(ExaminationSlot).filter(
        ExaminationSlot.id == booking.slot_id,
        ExaminationSlot.available_seats < ExaminationSlot.max_capacity,
    ).update(
        {
            ExaminationSlot.available_seats: ExaminationSlot.available_seats + 1,
            ExaminationSlot.status: case(
                (ExaminationSlot.status.in_(["OPEN", "FULL"]), "OPEN"),
                else_=ExaminationSlot.status,
            ),
        },
        synchronize_session=False,
    )

    booking.status = "CANCELLED"
    booking.cancelled_at = now
    booking.cancellation_reason = (reason or "Cancelled by student").strip()

    db.session.add(
        BookingAuditLog(
            booking_id=booking.id,
            actor_id=student_user.id,
            action="CANCELLED",
            details=f"Cancelled booking {booking.booking_reference}. Reason: {booking.cancellation_reason}",
        )
    )
    db.session.commit()
    return booking


def reschedule_booking_by_admin(admin_user, booking_id, new_slot_id, notes):
    """
    Move an active booking to a different slot of the same examination under Admin authority.
    """
    if not admin_user.is_admin:
        raise BusinessRuleError("Only administrators can reschedule bookings.")

    booking = db.session.get(Booking, booking_id)
    if booking is None:
        raise BusinessRuleError("Booking record not found.")

    if booking.status not in ("BOOKED", "RESCHEDULED"):
        raise BusinessRuleError("Only active bookings can be rescheduled.")

    if booking.evaluation is not None:
        raise BusinessRuleError("Bookings that already have an evaluation cannot be rescheduled.")

    new_slot = db.session.get(ExaminationSlot, new_slot_id)
    if new_slot is None:
        raise BusinessRuleError("Target examination slot not found.")

    if new_slot.examination_id != booking.examination_id:
        raise BusinessRuleError("Target slot must belong to the same examination.")

    if new_slot.id == booking.slot_id:
        raise BusinessRuleError("Booking is already assigned to the selected slot.")

    if new_slot.status in ("CLOSED", "CANCELLED"):
        raise BusinessRuleError("Cannot reschedule into a closed or cancelled slot.")

    # Reserve a seat on the target slot atomically.
    reserved = (
        db.session.query(ExaminationSlot)
        .filter(
            ExaminationSlot.id == new_slot.id,
            ExaminationSlot.available_seats > 0,
            ExaminationSlot.status == "OPEN",
        )
        .update(
            {
                ExaminationSlot.available_seats: ExaminationSlot.available_seats - 1,
                ExaminationSlot.status: case(
                    (ExaminationSlot.available_seats - 1 == 0, "FULL"),
                    else_="OPEN",
                ),
            },
            synchronize_session=False,
        )
    )
    if reserved == 0:
        db.session.rollback()
        raise BusinessRuleError("Target slot has no available seats.")

    old_slot = db.session.get(ExaminationSlot, booking.slot_id)
    old_slot_code = old_slot.slot_code if old_slot else str(booking.slot_id)

    # Release seat on the previous slot.
    db.session.query(ExaminationSlot).filter(
        ExaminationSlot.id == booking.slot_id,
        ExaminationSlot.available_seats < ExaminationSlot.max_capacity,
    ).update(
        {
            ExaminationSlot.available_seats: ExaminationSlot.available_seats + 1,
            ExaminationSlot.status: case(
                (ExaminationSlot.status.in_(["OPEN", "FULL"]), "OPEN"),
                else_=ExaminationSlot.status,
            ),
        },
        synchronize_session=False,
    )

    now = utc_now()
    booking.slot_id = new_slot.id
    booking.status = "RESCHEDULED"
    booking.rescheduled_at = now
    booking.rescheduled_by_id = admin_user.id
    booking.reschedule_notes = notes.strip()

    db.session.add(
        BookingAuditLog(
            booking_id=booking.id,
            actor_id=admin_user.id,
            action="RESCHEDULED",
            details=(
                f"Rescheduled from {old_slot_code} to {new_slot.slot_code}. "
                f"Note: {booking.reschedule_notes}"
            ),
        )
    )
    db.session.commit()
    return booking
