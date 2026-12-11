from urllib.parse import urlparse

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from extensions import db
from forms import ExaminerRegistrationForm, LoginForm, StudentRegistrationForm
from models import ExaminerProfile, StudentProfile, User
from services import generate_user_code

auth_bp = Blueprint("auth", __name__)


def _dashboard_for_role(role):
    if role == "admin":
        return url_for("admin.dashboard")
    if role == "examiner":
        return url_for("examiner.dashboard")
    return url_for("student.dashboard")


def _is_safe_next_url(target):
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_role(current_user.role))
    return render_template("auth/landing.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_role(current_user.role))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()

        if user is None or not user.check_password(form.password.data):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", form=form), 401

        if not user.is_active:
            flash(
                "This account has been deactivated by an administrator.",
                "danger",
            )
            return render_template("auth/login.html", form=form), 403

        login_user(user)
        flash(f"Welcome back to EXAMVERSE, {user.full_name}.", "success")

        next_page = request.args.get("next")
        if _is_safe_next_url(next_page):
            return redirect(next_page)
        return redirect(_dashboard_for_role(user.role))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register/student", methods=["GET", "POST"])
def register_student():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_role(current_user.role))

    form = StudentRegistrationForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        roll_number = form.roll_number.data.strip().upper()

        if User.query.filter_by(email=email).first() is not None:
            flash("An account with this email already exists.", "danger")
            return render_template("auth/register_student.html", form=form), 400

        if StudentProfile.query.filter_by(roll_number=roll_number).first() is not None:
            flash("This roll number is already registered.", "danger")
            return render_template("auth/register_student.html", form=form), 400

        user = User(
            user_code=generate_user_code("student", User),
            email=email,
            full_name=form.full_name.data.strip(),
            role="student",
            is_active=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        profile = StudentProfile(
            user_id=user.id,
            roll_number=roll_number,
            department=form.department.data,
            semester=form.semester.data,
            phone=(form.phone.data or "").strip() or None,
        )
        db.session.add(profile)
        db.session.commit()

        flash(
            f"Student account created ({user.user_code}). You can now sign in.",
            "success",
        )
        return redirect(url_for("auth.login"))

    return render_template("auth/register_student.html", form=form)


@auth_bp.route("/register/examiner", methods=["GET", "POST"])
def register_examiner():
    if current_user.is_authenticated:
        return redirect(_dashboard_for_role(current_user.role))

    form = ExaminerRegistrationForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        employee_id = form.employee_id.data.strip().upper()

        if User.query.filter_by(email=email).first() is not None:
            flash("An account with this email already exists.", "danger")
            return render_template("auth/register_examiner.html", form=form), 400

        if ExaminerProfile.query.filter_by(employee_id=employee_id).first() is not None:
            flash("This employee ID is already registered.", "danger")
            return render_template("auth/register_examiner.html", form=form), 400

        user = User(
            user_code=generate_user_code("examiner", User),
            email=email,
            full_name=form.full_name.data.strip(),
            role="examiner",
            is_active=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        profile = ExaminerProfile(
            user_id=user.id,
            employee_id=employee_id,
            department=form.department.data,
            designation=form.designation.data.strip(),
            specialization=(form.specialization.data or "").strip() or None,
            approval_status="pending",
        )
        db.session.add(profile)
        db.session.commit()

        flash(
            "Examiner registration submitted! Your account is pending administrator approval.",
            "info",
        )
        return redirect(url_for("auth.login"))

    return render_template("auth/register_examiner.html", form=form)


@auth_bp.route("/register/admin", methods=["GET", "POST"])
def register_admin_blocked():
    """Public administrator registration is strictly prohibited."""
    abort(403)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out of EXAMVERSE.", "info")
    return redirect(url_for("auth.login"))
