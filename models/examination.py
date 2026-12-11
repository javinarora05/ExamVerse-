from sqlalchemy import CheckConstraint

from extensions import db
from models.user import utc_now

EXAM_TYPES = ("Viva", "Practical", "Project Demo", "Assessment")
EXAM_STATUSES = ("Draft", "Active", "Completed", "Archived")
SLOT_STATUSES = ("OPEN", "FULL", "CLOSED", "CANCELLED")


class Examination(db.Model):
    """Examination event configured with timelines, rubrics, and examiner assignments."""

    __tablename__ = "examinations"

    id = db.Column(db.Integer, primary_key=True)
    exam_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    course_id = db.Column(
        db.Integer,
        db.ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exam_type = db.Column(db.String(30), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    max_marks = db.Column(db.Integer, nullable=False, default=100)
    passing_marks = db.Column(db.Integer, nullable=False, default=40)
    duration_minutes = db.Column(db.Integer, nullable=False, default=30)

    slot_creation_start = db.Column(db.DateTime, nullable=False)
    slot_creation_end = db.Column(db.DateTime, nullable=False)
    booking_start = db.Column(db.DateTime, nullable=False)
    booking_end = db.Column(db.DateTime, nullable=False)
    cancellation_deadline = db.Column(db.DateTime, nullable=False)

    slot_creation_open = db.Column(db.Boolean, default=True, nullable=False)
    booking_open = db.Column(db.Boolean, default=True, nullable=False)
    results_published = db.Column(db.Boolean, default=False, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Active", index=True)

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    course = db.relationship("Course", back_populates="examinations")
    created_by = db.relationship("User", foreign_keys=[created_by_id])
    rubrics = db.relationship(
        "ExaminationRubric",
        back_populates="examination",
        order_by="ExaminationRubric.display_order",
        cascade="all, delete-orphan",
    )
    assignments = db.relationship(
        "ExaminerAssignment",
        back_populates="examination",
        cascade="all, delete-orphan",
    )
    slots = db.relationship(
        "ExaminationSlot",
        back_populates="examination",
        order_by="ExaminationSlot.slot_date, ExaminationSlot.start_time",
        cascade="all, delete-orphan",
    )
    bookings = db.relationship("Booking", back_populates="examination")

    def can_create_slots(self, now=None):
        """Return True only when examination is active, open for slot creation, and within window."""
        now = now or utc_now()
        return (
            self.status == "Active"
            and self.slot_creation_open
            and self.slot_creation_start <= now <= self.slot_creation_end
        )

    def can_book_slots(self, now=None):
        """Return True only when examination is active, open for booking, and within booking window."""
        now = now or utc_now()
        return (
            self.status == "Active"
            and self.booking_open
            and self.booking_start <= now <= self.booking_end
        )

    def can_cancel_booking(self, now=None):
        """Return True when current time is on or before cancellation deadline and exam is not archived."""
        now = now or utc_now()
        return self.status in ("Active", "Draft") and now <= self.cancellation_deadline

    @property
    def rubric_total_marks(self):
        return sum(r.max_marks for r in self.rubrics)

    @property
    def active_examiner_ids(self):
        return [a.examiner_id for a in self.assignments if a.is_active]

    def __repr__(self):
        return f"<Examination {self.exam_code}: {self.title}>"


class ExaminerAssignment(db.Model):
    """Maps approved examiners to examinations they are authorized to conduct."""

    __tablename__ = "examiner_assignments"
    __table_args__ = (
        db.UniqueConstraint("examination_id", "examiner_id", name="uq_exam_examiner"),
    )

    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    examiner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    assigned_at = db.Column(db.DateTime, default=utc_now, nullable=False)

    examination = db.relationship("Examination", back_populates="assignments")
    examiner = db.relationship("User", foreign_keys=[examiner_id])
    assigned_by = db.relationship("User", foreign_keys=[assigned_by_id])

    def __repr__(self):
        return f"<ExaminerAssignment exam={self.examination_id} examiner={self.examiner_id}>"


class ExaminationRubric(db.Model):
    """Structured grading criterion attached to an examination."""

    __tablename__ = "examination_rubrics"

    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    criterion_name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    max_marks = db.Column(db.Integer, nullable=False)
    display_order = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    examination = db.relationship("Examination", back_populates="rubrics")

    def __repr__(self):
        return f"<Rubric {self.criterion_name} ({self.max_marks}m)>"


class ExaminationSlot(db.Model):
    """Individual scheduled examination session hosted by an assigned examiner."""

    __tablename__ = "examination_slots"
    __table_args__ = (
        CheckConstraint("max_capacity > 0", name="ck_slot_max_capacity_pos"),
        CheckConstraint("available_seats >= 0", name="ck_slot_avail_nonneg"),
        CheckConstraint("available_seats <= max_capacity", name="ck_slot_avail_le_max"),
    )

    id = db.Column(db.Integer, primary_key=True)
    slot_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    examination_id = db.Column(
        db.Integer,
        db.ForeignKey("examinations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    examiner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    slot_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    venue = db.Column(db.String(120), nullable=False)
    max_capacity = db.Column(db.Integer, nullable=False)
    available_seats = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="OPEN", index=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    examination = db.relationship("Examination", back_populates="slots")
    examiner = db.relationship("User", foreign_keys=[examiner_id])
    bookings = db.relationship("Booking", back_populates="slot")

    @property
    def booked_seats(self):
        return self.max_capacity - self.available_seats

    @property
    def has_active_bookings(self):
        return any(b.status != "CANCELLED" for b in self.bookings)

    def sync_status_from_seats(self):
        """Ensure OPEN/FULL status mirrors available_seats unless manually CLOSED/CANCELLED."""
        if self.status in ("CLOSED", "CANCELLED"):
            return
        self.status = "FULL" if self.available_seats == 0 else "OPEN"

    def __repr__(self):
        return f"<ExaminationSlot {self.slot_code} ({self.available_seats}/{self.max_capacity})>"
