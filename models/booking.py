from sqlalchemy import Index, text

from extensions import db
from models.user import utc_now

BOOKING_STATUSES = ("BOOKED", "RESCHEDULED", "CANCELLED", "COMPLETED")


class Booking(db.Model):
    """Student reservation for an examination slot, preserving full cancellation history."""

    __tablename__ = "bookings"
    __table_args__ = (
        Index(
            "uq_active_booking_per_student_exam",
            "student_id",
            "examination_id",
            unique=True,
            sqlite_where=text("status != 'CANCELLED'"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    booking_reference = db.Column(db.String(32), unique=True, nullable=False, index=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id"),
        nullable=False,
        index=True,
    )
    slot_id = db.Column(
        db.Integer,
        db.ForeignKey("examination_slots.id"),
        nullable=False,
        index=True,
    )
    status = db.Column(db.String(20), nullable=False, default="BOOKED", index=True)
    booked_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    cancellation_reason = db.Column(db.String(255), nullable=True)
    rescheduled_at = db.Column(db.DateTime, nullable=True)
    rescheduled_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reschedule_notes = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    student = db.relationship("User", foreign_keys=[student_id])
    rescheduled_by = db.relationship("User", foreign_keys=[rescheduled_by_id])
    examination = db.relationship("Examination", back_populates="bookings")
    slot = db.relationship("ExaminationSlot", back_populates="bookings")
    evaluation = db.relationship("Evaluation", back_populates="booking", uselist=False)
    audit_logs = db.relationship(
        "BookingAuditLog",
        back_populates="booking",
        order_by="BookingAuditLog.created_at.desc()",
    )

    @property
    def is_active_booking(self):
        return self.status != "CANCELLED"

    def __repr__(self):
        return f"<Booking {self.booking_reference} [{self.status}]>"


class BookingAuditLog(db.Model):
    """Immutable historical record of booking, cancellation, reschedule, and reassignment events."""

    __tablename__ = "booking_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=True, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(50), nullable=False)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    booking = db.relationship("Booking", back_populates="audit_logs")
    actor = db.relationship("User", foreign_keys=[actor_id])

    def __repr__(self):
        return f"<BookingAuditLog {self.action} booking={self.booking_id}>"
