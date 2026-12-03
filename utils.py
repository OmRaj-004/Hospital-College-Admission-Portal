from functools import wraps
import json
from flask import session, redirect, url_for, flash
from config import Config


def login_required(view):
    """Redirect unauthenticated users to the login page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    """Restrict access to users whose role is in allowed_roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please sign in to continue.", "error")
                return redirect(url_for("auth.login"))
            if session.get("user_role") not in allowed_roles:
                flash("You do not have permission to access this page.", "error")
                return redirect(url_for("applicant.dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def allowed_file(filename: str) -> bool:
    """Check whether the uploaded filename has an allowed extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS


def parse_json_field(value):
    """Safely parse a JSON/JSONB field into a Python dict."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return {}
