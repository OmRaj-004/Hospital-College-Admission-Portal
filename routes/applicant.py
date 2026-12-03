import json
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from db import query_all, query_one, execute, audit_log
from utils import login_required, roles_required, parse_json_field

applicant_bp = Blueprint("applicant", __name__)


@applicant_bp.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("applicant.dashboard"))
    return redirect(url_for("auth.login"))


@applicant_bp.route("/dashboard")
@login_required
def dashboard():
    role = session.get("user_role")

    if role in ("admin", "verification_staff"):
        stats = {
            "total_applications": query_one("SELECT COUNT(*) AS cnt FROM applications")["cnt"],
            "pending_verification": query_one(
                "SELECT COUNT(*) AS cnt FROM applications WHERE status IN ('submitted', 'under_verification')"
            )["cnt"],
            "verified": query_one("SELECT COUNT(*) AS cnt FROM applications WHERE status = 'verified'")["cnt"],
            "selected": query_one("SELECT COUNT(*) AS cnt FROM applications WHERE status = 'selected'")["cnt"],
            "rejected": query_one("SELECT COUNT(*) AS cnt FROM applications WHERE status = 'rejected'")["cnt"],
            "pending_documents": query_one(
                "SELECT COUNT(*) AS cnt FROM documents WHERE verification_status = 'pending'"
            )["cnt"],
        }
        recent_applications = query_all(
            """
            SELECT a.id, a.status, a.submitted_at, a.updated_at,
                   c.course_name, c.course_code, u.name AS applicant_name
            FROM applications a
            JOIN courses c ON c.id = a.course_id
            JOIN applicants ap ON ap.id = a.applicant_id
            JOIN users u ON u.id = ap.user_id
            ORDER BY a.updated_at DESC
            LIMIT 6
            """
        )
        return render_template(
            "dashboard.html",
            stats=stats,
            recent_applications=recent_applications,
        )

    applicant_id = session.get("applicant_id")
    my_apps = query_all(
        """
        SELECT a.id, a.status, a.submitted_at, a.updated_at,
               c.course_name, c.course_code, c.seat_capacity
        FROM applications a
        JOIN courses c ON c.id = a.course_id
        WHERE a.applicant_id = %s
        ORDER BY a.updated_at DESC
        """,
        (applicant_id,),
    )
    courses = query_all("SELECT * FROM courses WHERE is_active = TRUE ORDER BY course_name")
    return render_template("dashboard.html", my_apps=my_apps, courses=courses)


@applicant_bp.route("/apply", methods=["GET", "POST"])
@roles_required("applicant")
def apply():
    applicant_id = session.get("applicant_id")
    courses = query_all("SELECT * FROM courses WHERE is_active = TRUE ORDER BY course_name")

    if request.method == "POST":
        course_id = request.form.get("course_id", type=int)
        action = request.form.get("action", "draft")
        status = "submitted" if action == "submit" else "draft"

        if not course_id:
            flash("Please select a course.", "error")
            return redirect(url_for("applicant.apply"))

        personal_details = {
            "full_name": request.form.get("full_name", "").strip(),
            "email": request.form.get("email", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "date_of_birth": request.form.get("date_of_birth", "").strip(),
            "gender": request.form.get("gender", "").strip(),
            "address": request.form.get("address", "").strip(),
        }
        academic_details = {
            "percentage": request.form.get("percentage", "").strip(),
            "board_name": request.form.get("board_name", "").strip(),
            "year_of_passing": request.form.get("year_of_passing", "").strip(),
            "entrance_score": request.form.get("entrance_score", "").strip(),
        }
        preferences = {
            "course_id": course_id,
            "second_choice": request.form.get("second_choice", "").strip(),
            "hostel_required": request.form.get("hostel_required") == "on",
        }

        existing = query_one(
            "SELECT id, status FROM applications WHERE applicant_id = %s AND course_id = %s",
            (applicant_id, course_id),
        )

        if existing:
            if existing["status"] in ("rejected", "admitted"):
                flash(f"Application is already {existing['status']} and cannot be modified.", "error")
                return redirect(url_for("applicant.application_detail", app_id=existing["id"]))

            execute(
                """
                UPDATE applications
                SET personal_details = %s::jsonb,
                    academic_details = %s::jsonb,
                    preferences = %s::jsonb,
                    status = %s,
                    submitted_at = CASE WHEN %s = 'submitted' AND submitted_at IS NULL THEN CURRENT_TIMESTAMP ELSE submitted_at END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (
                    json.dumps(personal_details),
                    json.dumps(academic_details),
                    json.dumps(preferences),
                    status,
                    status,
                    existing["id"],
                ),
            )
            app_id = existing["id"]
            audit_log(session["user_id"], "APPLICATION_UPDATE", "applications", app_id, f"Updated application ({status}) for course {course_id}")
        else:
            row = execute(
                """
                INSERT INTO applications (applicant_id, course_id, personal_details, academic_details, preferences, status, submitted_at)
                VALUES (%s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, CASE WHEN %s = 'submitted' THEN CURRENT_TIMESTAMP ELSE NULL END)
                RETURNING id
                """,
                (
                    applicant_id,
                    course_id,
                    json.dumps(personal_details),
                    json.dumps(academic_details),
                    json.dumps(preferences),
                    status,
                    status,
                ),
                returning=True,
            )
            app_id = row["id"]
            audit_log(session["user_id"], "APPLICATION_CREATE", "applications", app_id, f"Created application ({status}) for course {course_id}")

        if status == "submitted":
            flash("Application submitted! You can upload or manage supporting documents below.", "success")
        else:
            flash("Draft saved successfully.", "info")
        return redirect(url_for("applicant.application_detail", app_id=app_id))

    draft = query_one(
        """
        SELECT * FROM applications
        WHERE applicant_id = %s AND status = 'draft'
        ORDER BY updated_at DESC
        LIMIT 1
        """,
        (applicant_id,),
    )
    personal = parse_json_field(draft["personal_details"]) if draft else {
        "full_name": session.get("user_name", ""),
        "email": session.get("user_email", ""),
    }
    academic = parse_json_field(draft["academic_details"]) if draft else {}
    preferences = parse_json_field(draft["preferences"]) if draft else {}

    return render_template(
        "apply.html",
        courses=courses,
        draft=draft,
        personal=personal,
        academic=academic,
        preferences=preferences,
    )


@applicant_bp.route("/applications")
@roles_required("applicant")
def my_applications():
    applicant_id = session.get("applicant_id")
    applications = query_all(
        """
        SELECT a.id, a.status, a.submitted_at, a.updated_at,
               c.course_name, c.course_code, c.seat_capacity
        FROM applications a
        JOIN courses c ON c.id = a.course_id
        WHERE a.applicant_id = %s
        ORDER BY a.updated_at DESC
        """,
        (applicant_id,),
    )
    return render_template("my_applications.html", applications=applications)


@applicant_bp.route("/applications/<int:app_id>")
@login_required
def application_detail(app_id: int):
    role = session.get("user_role")
    applicant_id = session.get("applicant_id")

    sql = """
        SELECT a.*, c.course_name, c.course_code, c.eligibility_rule, c.seat_capacity,
               u.name AS applicant_name, u.email AS applicant_email
        FROM applications a
        JOIN courses c ON c.id = a.course_id
        JOIN applicants ap ON ap.id = a.applicant_id
        JOIN users u ON u.id = ap.user_id
        WHERE a.id = %s
    """
    params = [app_id]
    if role == "applicant":
        sql += " AND a.applicant_id = %s"
        params.append(applicant_id)

    application = query_one(sql, tuple(params))
    if not application:
        flash("Application not found.", "error")
        return redirect(url_for("applicant.dashboard"))

    documents = query_all(
        """
        SELECT id, document_type, original_filename, storage_key, file_size,
               mime_type, verification_status, rejection_reason, uploaded_at, verified_at
        FROM documents
        WHERE application_id = %s
        ORDER BY uploaded_at DESC
        """,
        (app_id,),
    )

    personal = parse_json_field(application["personal_details"])
    academic = parse_json_field(application["academic_details"])
    preferences = parse_json_field(application["preferences"])

    return render_template(
        "application_detail.html",
        application=application,
        documents=documents,
        personal=personal,
        academic=academic,
        preferences=preferences,
    )
