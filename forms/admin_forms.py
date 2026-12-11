from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateTimeLocalField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from models.examination import EXAM_STATUSES, EXAM_TYPES


class CourseForm(FlaskForm):
    code = StringField(
        "Course Code",
        validators=[DataRequired(), Length(min=2, max=24)],
    )
    title = StringField(
        "Course Title",
        validators=[DataRequired(), Length(min=3, max=150)],
    )
    department = SelectField(
        "Department",
        choices=[
            ("Computer Science", "Computer Science"),
            ("Software Engineering", "Software Engineering"),
            ("Artificial Intelligence", "Artificial Intelligence"),
            ("Data Science", "Data Science"),
            ("Electronics & Communication", "Electronics & Communication"),
        ],
        validators=[DataRequired()],
    )
    semester = IntegerField(
        "Semester",
        validators=[DataRequired(), NumberRange(min=1, max=10)],
        default=1,
    )
    credits = IntegerField(
        "Credits",
        validators=[DataRequired(), NumberRange(min=1, max=10)],
        default=4,
    )
    description = TextAreaField(
        "Course Description",
        validators=[Optional(), Length(max=1000)],
    )
    is_active = BooleanField("Active Course", default=True)
    submit = SubmitField("Save Course")


class ExaminationForm(FlaskForm):
    exam_code = StringField(
        "Examination Code",
        validators=[DataRequired(), Length(min=3, max=32)],
    )
    title = StringField(
        "Examination Title",
        validators=[DataRequired(), Length(min=3, max=150)],
    )
    course_id = SelectField(
        "Course",
        coerce=int,
        validators=[DataRequired()],
    )
    exam_type = SelectField(
        "Examination Type",
        choices=[(t, t) for t in EXAM_TYPES],
        validators=[DataRequired()],
    )
    description = TextAreaField(
        "Instructions & Scope",
        validators=[Optional(), Length(max=1500)],
    )
    max_marks = IntegerField(
        "Maximum Marks",
        validators=[DataRequired(), NumberRange(min=5, max=500)],
        default=100,
    )
    passing_marks = IntegerField(
        "Passing Marks",
        validators=[DataRequired(), NumberRange(min=1, max=500)],
        default=40,
    )
    duration_minutes = IntegerField(
        "Duration (Minutes)",
        validators=[DataRequired(), NumberRange(min=5, max=360)],
        default=30,
    )
    slot_creation_start = DateTimeLocalField(
        "Slot Creation Starts",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
    )
    slot_creation_end = DateTimeLocalField(
        "Slot Creation Ends",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
    )
    booking_start = DateTimeLocalField(
        "Student Booking Starts",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
    )
    booking_end = DateTimeLocalField(
        "Student Booking Ends",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
    )
    cancellation_deadline = DateTimeLocalField(
        "Cancellation Deadline",
        format="%Y-%m-%dT%H:%M",
        validators=[DataRequired()],
    )
    slot_creation_open = BooleanField("Allow Examiner Slot Creation", default=True)
    booking_open = BooleanField("Allow Student Booking", default=True)
    results_published = BooleanField("Publish Results to Students", default=False)
    status = SelectField(
        "Lifecycle Status",
        choices=[(s, s) for s in EXAM_STATUSES],
        default="Active",
        validators=[DataRequired()],
    )
    submit = SubmitField("Save Examination")

    def validate(self, extra_validators=None):
        is_valid = super().validate(extra_validators=extra_validators)
        if not is_valid:
            return False

        if self.passing_marks.data > self.max_marks.data:
            self.passing_marks.errors.append("Passing marks cannot exceed maximum marks.")
            is_valid = False

        if self.slot_creation_start.data >= self.slot_creation_end.data:
            self.slot_creation_end.errors.append("Slot creation end must be after start.")
            is_valid = False

        if self.booking_start.data >= self.booking_end.data:
            self.booking_end.errors.append("Booking end must be after booking start.")
            is_valid = False

        if self.cancellation_deadline.data > self.booking_end.data:
            self.cancellation_deadline.errors.append(
                "Cancellation deadline cannot be after the booking window ends."
            )
            is_valid = False

        return is_valid


class RubricForm(FlaskForm):
    criterion_name = StringField(
        "Criterion Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    description = TextAreaField(
        "Scoring Guidelines",
        validators=[Optional(), Length(max=500)],
    )
    max_marks = IntegerField(
        "Max Marks",
        validators=[DataRequired(), NumberRange(min=1, max=500)],
    )
    display_order = IntegerField(
        "Display Order",
        validators=[DataRequired(), NumberRange(min=1, max=50)],
        default=1,
    )
    submit = SubmitField("Add Criterion")


class AssignExaminerForm(FlaskForm):
    examiner_id = SelectField(
        "Select Approved Examiner",
        coerce=int,
        validators=[DataRequired()],
    )
    submit = SubmitField("Assign Examiner")


class RescheduleBookingForm(FlaskForm):
    new_slot_id = SelectField(
        "Target Examination Slot",
        coerce=int,
        validators=[DataRequired()],
    )
    reschedule_notes = StringField(
        "Administrative Reason / Note",
        validators=[DataRequired(), Length(min=3, max=255)],
    )
    submit = SubmitField("Confirm Reschedule")


class ReassignSlotExaminerForm(FlaskForm):
    new_examiner_id = SelectField(
        "Replacement Examiner",
        coerce=int,
        validators=[DataRequired()],
    )
    reason = StringField(
        "Reassignment Justification",
        validators=[DataRequired(), Length(min=3, max=255)],
    )
    submit = SubmitField("Reassign Examiner")
