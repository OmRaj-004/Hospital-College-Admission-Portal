import bcrypt
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import query_one, execute, audit_log

auth_bp = Blueprint("auth", __name__)


def _verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash (compatible with $2b$/$2a$)."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def _hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("applicant.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template("login.html")

        user = query_one(
            """
            SELECT u.id, u.name, u.email, u.password_hash, u.role, u.is_verified,
                   a.id AS applicant_id
            FROM users u
            LEFT JOIN applicants a ON a.user_id = u.id
            WHERE LOWER(u.email) = %s
            """,
            (email,),
        )

        if not user or not _verify_password(password, user["password_hash"]):
            flash("Invalid email or password.", "error")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        session["user_email"] = user["email"]
        session["user_role"] = user["role"]
        session["applicant_id"] = user["applicant_id"]

        audit_log(user["id"], "USER_LOGIN", "users", user["id"], f"User logged in: {email}")
        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("applicant.dashboard"))

    return render_template("login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("applicant.dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template("register.html")

        if confirm_password and password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html")

        existing = query_one("SELECT id FROM users WHERE LOWER(email) = %s", (email,))
        if existing:
            flash("An account with this email already exists.", "error")
            return render_template("register.html")

        password_hash = _hash_password(password)
        user = execute(
            """
            INSERT INTO users (name, email, password_hash, role, is_verified)
            VALUES (%s, %s, %s, 'applicant', TRUE)
            RETURNING id, name, email, role
            """,
            (name, email, password_hash),
            returning=True,
        )

        applicant = execute(
            "INSERT INTO applicants (user_id) VALUES (%s) RETURNING id",
            (user["id"],),
            returning=True,
        )

        session.clear()
        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        session["user_email"] = user["email"]
        session["user_role"] = user["role"]
        session["applicant_id"] = applicant["id"]

        audit_log(user["id"], "USER_REGISTER", "users", user["id"], f"New user registered: {email}")
        flash("Registration successful! Welcome to the Admission Portal.", "success")
        return redirect(url_for("applicant.dashboard"))

    return render_template("register.html")


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Demo in-place password reset without email confirmation (email verification to be added later)."""
    if "user_id" in session:
        return redirect(url_for("applicant.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not new_password or not confirm_password:
            flash("All fields are required.", "error")
            return render_template("login.html", show_forgot=True, forgot_email=email)

        if len(new_password) < 6:
            flash("New password must be at least 6 characters.", "error")
            return render_template("login.html", show_forgot=True, forgot_email=email)

        if new_password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("login.html", show_forgot=True, forgot_email=email)

        user = query_one("SELECT id, email FROM users WHERE LOWER(email) = %s", (email,))
        if not user:
            flash("No account found with that email address.", "error")
            return render_template("login.html", show_forgot=True, forgot_email=email)

        password_hash = _hash_password(new_password)
        execute(
            "UPDATE users SET password_hash = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
            (password_hash, user["id"]),
        )
        audit_log(user["id"], "PASSWORD_RESET_DEMO", "users", user["id"], f"Password reset in-place for {email}")

        flash("Password updated successfully. You can now sign in with your new password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("login.html", show_forgot=True, forgot_email="")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
