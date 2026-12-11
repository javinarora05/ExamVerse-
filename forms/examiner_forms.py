from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import DataRequired, Length, NumberRange


class ExaminationSlotForm(FlaskForm):
    examination_id = SelectField(
        "Assigned Examination",
        coerce=int,
        validators=[DataRequired()],
    )
    slot_date = DateField(
        "Session Date",
        format="%Y-%m-%d",
        validators=[DataRequired()],
    )
    start_time = TimeField(
        "Start Time",
        format="%H:%M",
        validators=[DataRequired()],
    )
    end_time = TimeField(
        "End Time",
        format="%H:%M",
        validators=[DataRequired()],
    )
    venue = StringField(
        "Venue / Lab / Room",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    max_capacity = IntegerField(
        "Maximum Student Capacity",
        validators=[DataRequired(), NumberRange(min=1, max=100)],
        default=5,
    )
    submit = SubmitField("Save Examination Slot")

    def validate(self, extra_validators=None):
        is_valid = super().validate(extra_validators=extra_validators)
        if not is_valid:
            return False
        if self.start_time.data >= self.end_time.data:
            self.end_time.errors.append("End time must be after start time.")
            is_valid = False
        return is_valid


class EvaluationHeaderForm(FlaskForm):
    remarks = TextAreaField(
        "Overall Examiner Remarks",
        validators=[DataRequired(), Length(min=3, max=1500)],
    )
    submit = SubmitField("Submit Final Evaluation")
