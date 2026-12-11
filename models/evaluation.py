from extensions import db
from models.user import utc_now


class Evaluation(db.Model):
    """Final assessment and remarks submitted by an authorized examiner for a booked student."""

    __tablename__ = "evaluations"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("bookings.id"),
        unique=True,
        nullable=False,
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
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    examiner_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    total_marks = db.Column(db.Float, nullable=False)
    max_marks = db.Column(db.Float, nullable=False)
    grade = db.Column(db.String(10), nullable=False)
    remarks = db.Column(db.Text, nullable=True)
    is_published = db.Column(db.Boolean, default=False, nullable=False)
    evaluated_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    booking = db.relationship("Booking", back_populates="evaluation")
    examination = db.relationship("Examination")
    slot = db.relationship("ExaminationSlot")
    student = db.relationship("User", foreign_keys=[student_id])
    examiner = db.relationship("User", foreign_keys=[examiner_id])
    criterion_scores = db.relationship(
        "EvaluationCriterionScore",
        back_populates="evaluation",
        cascade="all, delete-orphan",
    )

    @property
    def percentage(self):
        if not self.max_marks:
            return 0.0
        return round((self.total_marks / self.max_marks) * 100, 1)

    def __repr__(self):
        return f"<Evaluation booking={self.booking_id} {self.total_marks}/{self.max_marks}>"


class EvaluationCriterionScore(db.Model):
    """Per-rubric mark breakdown linked to an Evaluation."""

    __tablename__ = "evaluation_criterion_scores"
    __table_args__ = (
        db.UniqueConstraint("evaluation_id", "rubric_id", name="uq_eval_rubric"),
    )

    id = db.Column(db.Integer, primary_key=True)
    evaluation_id = db.Column(
        db.Integer,
        db.ForeignKey("evaluations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rubric_id = db.Column(
        db.Integer,
        db.ForeignKey("examination_rubrics.id", ondelete="CASCADE"),
        nullable=False,
    )
    marks_awarded = db.Column(db.Float, nullable=False)
    comment = db.Column(db.String(255), nullable=True)

    evaluation = db.relationship("Evaluation", back_populates="criterion_scores")
    rubric = db.relationship("ExaminationRubric")

    def __repr__(self):
        return f"<CriterionScore eval={self.evaluation_id} rubric={self.rubric_id} {self.marks_awarded}>"
