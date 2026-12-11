import os

from flask import Flask, render_template

from config import Config, INSTANCE_DIR
from extensions import csrf, db, login_manager
from models import EXAM_TYPES, User, utc_now
from routes import admin_bp, auth_bp, examiner_bp, student_bp
from seed import seed_initial_data


def create_app(config_class=Config):
    """Application factory for EXAMVERSE – Examination Management Portal."""
    app = Flask(__name__, instance_path=INSTANCE_DIR)
    app.config.from_object(config_class)

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(examiner_bp)
    app.register_blueprint(student_bp)

    @app.context_processor
    def inject_globals():
        return {
            "exam_types": EXAM_TYPES,
            "current_year": utc_now().year,
        }

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    with app.app_context():
        db.create_all()
        if not app.config.get("TESTING", False):
            seed_initial_data()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
