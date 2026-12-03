import hmac
import os
import secrets
from flask import Flask, session, render_template, request, abort
from config import Config
from routes.auth import auth_bp
from routes.applicant import applicant_bp
from routes.documents import documents_bp
from routes.admin import admin_bp


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

    app.register_blueprint(auth_bp)
    app.register_blueprint(applicant_bp)
    app.register_blueprint(documents_bp)
    app.register_blueprint(admin_bp)

    def generate_csrf_token() -> str:
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_hex(32)
        return session["_csrf_token"]

    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            expected = session.get("_csrf_token")
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            if not expected or not submitted or not hmac.compare_digest(expected, submitted):
                abort(400, description="Invalid or missing CSRF token. Please refresh and try again.")

    @app.context_processor
    def inject_user():
        return {
            "current_user": {
                "id": session.get("user_id"),
                "name": session.get("user_name"),
                "email": session.get("user_email"),
                "role": session.get("user_role"),
                "applicant_id": session.get("applicant_id"),
            }
            if "user_id" in session
            else None
        }

    @app.errorhandler(413)
    def file_too_large(_err):
        return render_template("error.html", code=413, message="Uploaded file exceeds the 5 MB limit."), 413

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, message="Page not found."), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
