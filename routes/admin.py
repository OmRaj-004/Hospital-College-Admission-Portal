from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from psycopg import errors as pg_errors
from db import get_connection, query_all, query_one, execute, audit_log
from utils import roles_required, parse_json_field

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/applications")
@roles_required("admin", "verification_staff")
def applications():
    status_filter = request.args.get("status", "").strip()
    course_filter = request.args.get("course_id", "").strip()
    search = request.args.get("search", "").strip()

    sql = """
        SELECT a.id, a.status, a.submitted_at, a.updated_at,
               c.course_name, c.course_code,
               u.name AS applicant_name, u.email AS applicant_email
        FROM applications a
        JOIN courses c ON c.id = a.course_id
        JOIN applicants ap ON ap.id = a.applicant_id
        JOIN users u ON u.id = ap.user_id
        WHERE 1=1
    """
    params = []

    if status_filter:
        sql += " AND a.status = %s"
        params.append(status_filter)

    if course_filter and course_filter.isdigit():
        sql += " AND a.course_id = %s"
        params.append(int(course_filter))

    if search:
        sql += " AND (u.name ILIKE %s OR u.email ILIKE %s OR CAST(a.id AS TEXT) = %s)"
        params.extend([f"%{search}%", f"%{search}%", search])

    sql += " ORDER BY a.updated_at DESC"

    apps = query_all(sql, tuple(params))
    courses = query_all("SELECT id, course_name, course_code FROM courses ORDER BY course_name")

    return render_template(
        "admin_applications.html",
        applications=apps,
        courses=courses,
        status_filter=status_filter,
        course_filter=course_filter,
        search=search,
    )


@admin_bp.route("/applications/<int:app_id>/status", methods=["POST"])
@roles_required("admin", "verification_staff")
def update_application_status(app_id: int):
    new_status = request.form.get("status", "").strip()
    valid_statuses = {
        "draft", "submitted", "under_verification", "verified",
        "rejected", "selected", "waiting", "admitted",
    }
    next_url = request.form.get("next") or url_for("admin.applications")

    if new_status not in valid_statuses:
        flash("Invalid status.", "error")
        return redirect(next_url)

    updated = execute(
        "UPDATE applications SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s RETURNING id",
        (new_status, app_id),
        returning=True,
    )
    if not updated:
        flash("Application not found.", "error")
        return redirect(next_url)

    audit_log(session["user_id"], "APPLICATION_STATUS_UPDATE", "applications", app_id, f"Status changed to {new_status}")
    flash(f"Application #{app_id} updated to '{new_status}'.", "success")
    return redirect(next_url)


@admin_bp.route("/courses", methods=["GET", "POST"])
@roles_required("admin")
def courses():
    if request.method == "POST":
        action = request.form.get("action", "create")

        if action == "create":
            course_name = request.form.get("course_name", "").strip()
            course_code = request.form.get("course_code", "").strip()
            eligibility_rule = request.form.get("eligibility_rule", "").strip()
            seat_capacity = request.form.get("seat_capacity", type=int) or 0
            description = request.form.get("description", "").strip()
            is_active = request.form.get("is_active") == "on"

            if not course_name or not course_code:
                flash("Course name and course code are required.", "error")
                return redirect(url_for("admin.courses"))

            try:
                created = execute(
                    """
                    INSERT INTO courses (course_name, course_code, eligibility_rule, seat_capacity, description, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (course_name, course_code, eligibility_rule, seat_capacity, description, is_active),
                    returning=True,
                )
                audit_log(session["user_id"], "COURSE_CREATE", "courses", created["id"], f"Created course {course_code}")
                flash("Course created successfully.", "success")
            except pg_errors.UniqueViolation:
                flash("Course code already exists.", "error")

            return redirect(url_for("admin.courses"))

        if action == "update":
            course_id = request.form.get("course_id", type=int)
            course_name = request.form.get("course_name", "").strip()
            course_code = request.form.get("course_code", "").strip()
            eligibility_rule = request.form.get("eligibility_rule", "").strip()
            seat_capacity = request.form.get("seat_capacity", type=int) or 0
            description = request.form.get("description", "").strip()
            is_active = request.form.get("is_active") == "on"

            execute(
                """
                UPDATE courses
                SET course_name = %s, course_code = %s, eligibility_rule = %s,
                    seat_capacity = %s, description = %s, is_active = %s,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (course_name, course_code, eligibility_rule, seat_capacity, description, is_active, course_id),
            )
            audit_log(session["user_id"], "COURSE_UPDATE", "courses", course_id, f"Updated course {course_code}")
            flash("Course updated successfully.", "success")
            return redirect(url_for("admin.courses"))

        if action == "delete":
            course_id = request.form.get("course_id", type=int)
            execute("DELETE FROM courses WHERE id = %s", (course_id,))
            audit_log(session["user_id"], "COURSE_DELETE", "courses", course_id, f"Deleted course {course_id}")
            flash("Course deleted.", "info")
            return redirect(url_for("admin.courses"))

    course_list = query_all(
        """
        SELECT c.*,
               (SELECT COUNT(*) FROM applications a WHERE a.course_id = c.id) AS application_count
        FROM courses c
        ORDER BY c.course_name
        """
    )
    return render_template("admin_courses.html", courses=course_list)


@admin_bp.route("/verify")
@roles_required("admin", "verification_staff")
def document_verification():
    status_filter = request.args.get("status", "pending").strip()
    sql = """
        SELECT d.id, d.application_id, d.document_type, d.original_filename,
               d.file_size, d.verification_status, d.rejection_reason, d.uploaded_at,
               u.name AS applicant_name, u.email AS applicant_email,
               c.course_name, c.course_code
        FROM documents d
        JOIN applications a ON a.id = d.application_id
        JOIN applicants ap ON ap.id = a.applicant_id
        JOIN users u ON u.id = ap.user_id
        JOIN courses c ON c.id = a.course_id
        WHERE 1=1
    """
    params = []
    if status_filter and status_filter != "all":
        sql += " AND d.verification_status = %s"
        params.append(status_filter)

    sql += " ORDER BY d.uploaded_at DESC"
    documents = query_all(sql, tuple(params))

    return render_template(
        "document_verification.html",
        documents=documents,
        status_filter=status_filter,
    )


@admin_bp.route("/merit", methods=["GET"])
@roles_required("admin", "verification_staff")
def merit():
    courses = query_all("SELECT id, course_name, course_code, seat_capacity FROM courses ORDER BY course_name")
    selected_course_id = request.args.get("course_id", type=int)
    if not selected_course_id and courses:
        selected_course_id = courses[0]["id"]

    merit_lists = []
    selected_list_id = request.args.get("list_id", type=int)
    entries = []

    if selected_course_id:
        merit_lists = query_all(
            """
            SELECT ml.*, c.course_name, c.course_code
            FROM merit_lists ml
            JOIN courses c ON c.id = ml.course_id
            WHERE ml.course_id = %s
            ORDER BY ml.round DESC, ml.created_at DESC
            """,
            (selected_course_id,),
        )
        if not selected_list_id and merit_lists:
            selected_list_id = merit_lists[0]["id"]

    if selected_list_id:
        entries = query_all(
            """
            SELECT me.id, me.score, me.rank, me.allocation_status,
                   a.id AS application_id, u.name AS applicant_name, u.email AS applicant_email
            FROM merit_entries me
            JOIN applications a ON a.id = me.application_id
            JOIN applicants ap ON ap.id = a.applicant_id
            JOIN users u ON u.id = ap.user_id
            WHERE me.merit_list_id = %s
            ORDER BY me.rank ASC
            """,
            (selected_list_id,),
        )

    return render_template(
        "merit_list.html",
        courses=courses,
        selected_course_id=selected_course_id,
        merit_lists=merit_lists,
        selected_list_id=selected_list_id,
        entries=entries,
    )


@admin_bp.route("/merit/generate", methods=["POST"])
@roles_required("admin")
def generate_merit_list():
    course_id = request.form.get("course_id", type=int)
    round_num = request.form.get("round", type=int) or 1

    if not course_id:
        flash("Please select a course.", "error")
        return redirect(url_for("admin.merit"))

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT seat_capacity FROM courses WHERE id = %s", (course_id,))
            course = cur.fetchone()
            if not course:
                flash("Course not found.", "error")
                return redirect(url_for("admin.merit"))

            seat_capacity = course["seat_capacity"]

            cur.execute(
                """
                SELECT a.id, a.academic_details, a.submitted_at, u.name AS applicant_name
                FROM applications a
                JOIN applicants ap ON ap.id = a.applicant_id
                JOIN users u ON u.id = ap.user_id
                WHERE a.course_id = %s AND a.status IN ('submitted', 'verified')
                ORDER BY a.submitted_at ASC NULLS LAST
                """,
                (course_id,),
            )
            apps = cur.fetchall()

            scored = []
            for app in apps:
                academic = parse_json_field(app["academic_details"])
                raw_score = academic.get("percentage") or academic.get("marks") or 0
                try:
                    score = float(raw_score)
                except (TypeError, ValueError):
                    score = 0.0
                scored.append({
                    "application_id": app["id"],
                    "score": score,
                    "submitted_at": app["submitted_at"],
                })

            # Sort by score DESC, then earlier submitted_at ASC
            scored.sort(key=lambda x: (-x["score"], x["submitted_at"].timestamp() if x["submitted_at"] else float("inf")))

            cur.execute(
                "UPDATE merit_lists SET status = 'final' WHERE course_id = %s AND round = %s AND status = 'provisional'",
                (course_id, round_num),
            )
            cur.execute(
                """
                INSERT INTO merit_lists (course_id, round, version, status)
                VALUES (%s, %s, 1, 'provisional')
                RETURNING id
                """,
                (course_id, round_num),
            )
            merit_list_id = cur.fetchone()["id"]

            for idx, item in enumerate(scored):
                rank = idx + 1
                alloc_status = "selected" if rank <= seat_capacity else "waiting"
                cur.execute(
                    """
                    INSERT INTO merit_entries (merit_list_id, application_id, score, rank, allocation_status)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (merit_list_id, item["application_id"], item["score"], rank, alloc_status),
                )
                cur.execute(
                    "UPDATE applications SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
                    (alloc_status, item["application_id"]),
                )

    audit_log(
        session["user_id"],
        "MERIT_LIST_GENERATE",
        "merit_lists",
        merit_list_id,
        f"Generated merit list for course {course_id} round {round_num}",
    )
    flash(f"Merit list generated with {len(scored)} ranked applicant(s).", "success")
    return redirect(url_for("admin.merit", course_id=course_id, list_id=merit_list_id))


@admin_bp.route("/merit/<int:list_id>/publish", methods=["POST"])
@roles_required("admin")
def publish_merit_list(list_id: int):
    status = request.form.get("status", "final")
    course_id = request.form.get("course_id", type=int)

    if status not in ("provisional", "final"):
        flash("Invalid status.", "error")
        return redirect(url_for("admin.merit", course_id=course_id))

    execute(
        """
        UPDATE merit_lists
        SET status = %s,
            published_at = CASE WHEN %s = 'final' THEN CURRENT_TIMESTAMP ELSE published_at END
        WHERE id = %s
        """,
        (status, status, list_id),
    )
    audit_log(session["user_id"], "MERIT_LIST_PUBLISH", "merit_lists", list_id, f"Published merit list as {status}")
    flash(f"Merit list published as {status}.", "success")
    return redirect(url_for("admin.merit", course_id=course_id, list_id=list_id))


@admin_bp.route("/audit")
@roles_required("admin")
def audit_logs():
    logs = query_all(
        """
        SELECT al.*, u.name AS actor_name, u.email AS actor_email
        FROM audit_logs al
        LEFT JOIN users u ON u.id = al.actor_id
        ORDER BY al.created_at DESC
        LIMIT 100
        """
    )
    return render_template("audit_logs.html", logs=logs)
