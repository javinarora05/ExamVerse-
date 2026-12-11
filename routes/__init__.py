from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.examiner import examiner_bp
from routes.student import student_bp

__all__ = ["auth_bp", "admin_bp", "examiner_bp", "student_bp"]
