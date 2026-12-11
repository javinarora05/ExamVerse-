from functools import wraps

from flask import abort, flash, redirect, url_for
from flask_login import current_user


def role_required(*allowed_roles):
    """Ensure authenticated user belongs to one of the specified roles."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login"))
            if not current_user.is_active:
                flash("Your account is currently deactivated.", "danger")
                return redirect(url_for("auth.login"))
            if current_user.role not in allowed_roles:
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def approved_examiner_required(view_func):
    """Restrict examiner operational routes to approved, active examiners only."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if current_user.role != "examiner":
            abort(403)
        if not current_user.is_approved_examiner:
            flash(
                "Examiner approval is required before managing slots or evaluating students.",
                "warning",
            )
            return redirect(url_for("examiner.dashboard"))
        return view_func(*args, **kwargs)

    return wrapped


def generate_user_code(role, model_cls):
    """Generate a human-readable unique user code such as STU-0005 or EXM-0004."""
    prefix_map = {"admin": "ADM", "examiner": "EXM", "student": "STU"}
    prefix = prefix_map.get(role, "USR")
    count = model_cls.query.filter_by(role=role).count() + 1
    candidate = f"{prefix}-{count:04d}"
    while model_cls.query.filter_by(user_code=candidate).first() is not None:
        count += 1
        candidate = f"{prefix}-{count:04d}"
    return candidate
