from flask_wtf import FlaskForm
from wtforms import IntegerField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, NumberRange, Optional, Regexp

EMAIL_REGEX = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class LoginForm(FlaskForm):
    email = StringField(
        "Email Address",
        validators=[
            DataRequired(message="Email is required."),
            Regexp(EMAIL_REGEX, message="Enter a valid email address."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Password is required.")],
    )
    submit = SubmitField("Sign In")


class StudentRegistrationForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    email = StringField(
        "Institutional Email",
        validators=[
            DataRequired(),
            Length(max=120),
            Regexp(EMAIL_REGEX, message="Enter a valid email address."),
        ],
    )
    roll_number = StringField(
        "Roll Number / Student ID",
        validators=[DataRequired(), Length(min=3, max=40)],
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
    phone = StringField(
        "Phone Number",
        validators=[Optional(), Length(max=20)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=6, max=64)],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Create Student Account")


class ExaminerRegistrationForm(FlaskForm):
    full_name = StringField(
        "Full Name",
        validators=[DataRequired(), Length(min=2, max=120)],
    )
    email = StringField(
        "Faculty Email",
        validators=[
            DataRequired(),
            Length(max=120),
            Regexp(EMAIL_REGEX, message="Enter a valid email address."),
        ],
    )
    employee_id = StringField(
        "Employee / Faculty ID",
        validators=[DataRequired(), Length(min=3, max=40)],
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
    designation = StringField(
        "Designation",
        validators=[DataRequired(), Length(min=2, max=100)],
    )
    specialization = StringField(
        "Area of Specialization",
        validators=[Optional(), Length(max=150)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=6, max=64)],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Submit Examiner Application")
