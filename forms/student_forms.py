from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional


class StudentProfileForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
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
    )
    phone = StringField(
        "Phone Number",
        validators=[Optional(), Length(max=20)],
    )
    bio = TextAreaField(
        "Academic Bio",
        validators=[Optional(), Length(max=500)],
    )
    submit = SubmitField("Update Profile")


class CancelBookingForm(FlaskForm):
    cancellation_reason = StringField(
        "Reason for Cancellation",
        validators=[Optional(), Length(max=255)],
    )
    submit = SubmitField("Cancel Booking")
