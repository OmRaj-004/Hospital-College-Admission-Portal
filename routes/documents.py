import os
import uuid
from flask import Blueprint, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.utils import secure_filename
from config import Config
from db import query_one, execute, audit_log
from utils import login_required, roles_required, allowed_file

documents_bp = Blueprint("documents", __name__)


@documents_bp.route("/documents/upload/<int:app_id>", methods=["POST"])
@login_required
def upload_document(app_id: int):
    application = query_one("SELECT id, applicant_id FROM applications WHERE id = %s", (app_id,))
    if not application:
        flash("Application not found.", "error")
        return redirect(url_for("applicant.dashboard"))

    if session.get("user_role") == "applicant" and application["applicant_id"] != session.get("applicant_id"):
        flash("You are not authorized to upload documents for this application.", "error")
        return redirect(url_for("applicant.dashboard"))

    file = request.files.get("document")
    document_type = request.form.get("document_type", "").strip()

    if not document_type:
        flash("Please select a document type.", "error")
        return redirect(url_for("applicant.application_detail", app_id=app_id))

    if not file or file.filename == "":
        flash("Please choose a file to upload.", "error")
        return redirect(url_for("applicant.application_detail", app_id=app_id))

    if not allowed_file(file.filename):
        flash("Invalid file type. Allowed: PDF, PNG, JPG, JPEG.", "error")
        return redirect(url_for("applicant.application_detail", app_id=app_id))

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    original_filename = secure_filename(file.filename)
    ext = original_filename.rsplit(".", 1)[1].lower()
    storage_key = f"{app_id}_{uuid.uuid4().hex}.{ext}"
    save_path = os.path.join(Config.UPLOAD_FOLDER, storage_key)
    file.save(save_path)

    file_size = os.path.getsize(save_path)
    mime_type = file.mimetype or "application/octet-stream"

    doc = execute(
        """
        INSERT INTO documents (application_id, document_type, original_filename, storage_key, file_size, mime_type, verification_status)
        VALUES (%s, %s, %s, %s, %s, %s, 'pending')
        RETURNING id
        """,
        (app_id, document_type, original_filename, storage_key, file_size, mime_type),
        returning=True,
    )

    audit_log(
        session["user_id"],
        "DOCUMENT_UPLOAD",
        "documents",
        doc["id"],
        f"Uploaded {document_type} for application {app_id}",
    )
    flash("Document uploaded successfully.", "success")
    return redirect(url_for("applicant.application_detail", app_id=app_id))


@documents_bp.route("/documents/<int:doc_id>/download")
@login_required
def download_document(doc_id: int):
    doc = query_one(
        """
        SELECT d.storage_key, d.original_filename, d.application_id, a.applicant_id
        FROM documents d
        JOIN applications a ON a.id = d.application_id
        WHERE d.id = %s
        """,
        (doc_id,),
    )
    if not doc:
        flash("Document not found.", "error")
        return redirect(url_for("applicant.dashboard"))

    if session.get("user_role") == "applicant" and doc["applicant_id"] != session.get("applicant_id"):
        flash("You are not authorized to download this document.", "error")
        return redirect(url_for("applicant.dashboard"))

    file_path = os.path.join(Config.UPLOAD_FOLDER, doc["storage_key"])
    if not os.path.exists(file_path):
        flash("File not found on server.", "error")
        return redirect(url_for("applicant.application_detail", app_id=doc["application_id"]))

    return send_from_directory(
        Config.UPLOAD_FOLDER,
        doc["storage_key"],
        as_attachment=True,
        download_name=doc["original_filename"],
    )


@documents_bp.route("/documents/<int:doc_id>/verify", methods=["POST"])
@roles_required("admin", "verification_staff")
def verify_document(doc_id: int):
    verification_status = request.form.get("verification_status", "").strip()
    rejection_reason = request.form.get("rejection_reason", "").strip() or None
    next_url = request.form.get("next") or url_for("admin.document_verification")

    if verification_status not in ("approved", "rejected", "re_upload_requested", "pending"):
        flash("Invalid verification status.", "error")
        return redirect(next_url)

    doc = execute(
        """
        UPDATE documents
        SET verification_status = %s,
            rejection_reason = %s,
            verified_at = CASE WHEN %s IN ('approved', 'rejected') THEN CURRENT_TIMESTAMP ELSE verified_at END,
            verified_by = %s
        WHERE id = %s
        RETURNING id, application_id, verification_status
        """,
        (verification_status, rejection_reason, verification_status, session["user_id"], doc_id),
        returning=True,
    )

    if not doc:
        flash("Document not found.", "error")
        return redirect(next_url)

    audit_log(
        session["user_id"],
        "DOCUMENT_VERIFY",
        "documents",
        doc_id,
        f"Document marked as {verification_status}",
    )
    flash(f"Document updated to '{verification_status}'.", "success")
    return redirect(next_url)
