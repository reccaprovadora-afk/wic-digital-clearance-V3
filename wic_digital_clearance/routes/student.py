"""Student self-service routes. Every query is scoped to the signed-in student."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort, current_app, send_file
from utils.auth import roles_required
from utils.file_handling import store_upload, resolve_upload
from services import (get_student_dashboard, initiate_clearance, upload_clearance_file,
                      create_document_request, audit, db)

student_bp = Blueprint("student", __name__, url_prefix="/student")

@student_bp.get("/dashboard")
@roles_required("student")
def dashboard():
    data = get_student_dashboard(session["user"]["id"])
    return render_template("student.html", **data)

@student_bp.post("/clearance/initiate")
@roles_required("student")
def initiate():
    initiate_clearance(session["user"]["id"], request.form.get("readiness_confirmed") == "yes")
    flash("Clearance has been initiated.", "success")
    return redirect(url_for("student.dashboard"))

@student_bp.post("/clearance/<int:step_number>/upload")
@roles_required("student")
def upload(step_number):
    data = get_student_dashboard(session["user"]["id"])
    upload_file = request.files.get("requirement_file")
    try:
        metadata = store_upload(upload_file, "clearance")
        upload_clearance_file(session["user"]["id"], data["student"]["id"], step_number, metadata)
        flash("Requirement uploaded successfully.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("student.dashboard"))

@student_bp.post("/documents/request")
@roles_required("student")
def request_document():
    try:
        tracking = create_document_request(session["user"]["id"],
            request.form.get("document_type", ""), request.form.get("purpose", ""))
        flash(f"Document request submitted. Tracking ID: {tracking}", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("student.dashboard"))

@student_bp.get("/files/<int:file_id>")
@roles_required("student")
def own_file(file_id):
    con = db()
    try:
        row = con.execute(
            """SELECT f.relative_path FROM clearance_files f
            JOIN clearance_steps cs ON cs.id=f.clearance_step_id
            JOIN clearances c ON c.id=cs.clearance_id
            JOIN students s ON s.id=c.student_id
            WHERE f.id=? AND s.user_id=?""",
            (file_id, session["user"]["id"]),
        ).fetchone()
    finally:
        con.close()
    if not row:
        abort(404)
    return send_file(resolve_upload(row["relative_path"]), as_attachment=False)
