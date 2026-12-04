"""Teacher and office workflows."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort, send_file
from utils.auth import roles_required
from utils.file_handling import resolve_upload
from services import (staff_dashboard, create_teacher_request, act_on_clearance_step,
                      list_step_files, db, audit)

teacher_bp = Blueprint("teacher", __name__, url_prefix="/teacher")
office_bp = Blueprint("office", __name__, url_prefix="/office")

@teacher_bp.get("/dashboard")
@roles_required("teacher")
def dashboard():
    filters = {key: request.args.get(key, "") for key in (
        "q","academic_level","course_strand","grade_year_level","section",
        "clearance_status","enrollment_status")}
    data = staff_dashboard("teacher", filters, session["user"]["id"])
    return render_template("teacher.html", **data, filters=filters)

@teacher_bp.post("/requirements")
@roles_required("teacher")
def requirement_request():
    try:
        create_teacher_request(session["user"]["id"], request.form.getlist("student_ids"),
            request.form.get("title", ""), request.form.get("description", ""),
            request.form.get("due_date", ""))
        flash("Requirement request sent to the selected COR-linked students.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("teacher.dashboard"))

@teacher_bp.post("/clearance/<int:student_id>/<int:step_number>/<action>")
@roles_required("teacher")
def teacher_clearance_action(student_id, step_number, action):
    try:
        act_on_clearance_step(session["user"], student_id, step_number, action,
            request.form.get("remarks", ""), request.form.get("deficiency_tag", ""))
        flash("Clearance action saved.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("teacher.dashboard"))

@office_bp.get("/dashboard")
@roles_required("cashier","library","academic_affairs","processing","guidance",
                "shs_coordinator","school_admin")
def dashboard():
    role = session["user"]["role_slug"]
    filters = {key: request.args.get(key, "") for key in (
        "q","academic_level","course_strand","grade_year_level","section",
        "clearance_status","enrollment_status")}
    data = staff_dashboard(role, filters, session["user"]["id"])
    return render_template("office.html", **data, filters=filters)

@office_bp.post("/clearance/<int:student_id>/<int:step_number>/<action>")
@roles_required("cashier","library","academic_affairs","processing","guidance",
                "shs_coordinator","school_admin")
def office_clearance_action(student_id, step_number, action):
    try:
        act_on_clearance_step(session["user"], student_id, step_number, action,
            request.form.get("remarks", ""), request.form.get("deficiency_tag", ""))
        flash("Clearance action saved.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("office.dashboard"))

@office_bp.get("/files/<int:file_id>")
@roles_required("teacher","cashier","library","academic_affairs","processing",
                "guidance","shs_coordinator","school_admin","registrar","admin")
def preview_file(file_id):
    con = db()
    try:
        row = con.execute(
            "SELECT relative_path FROM clearance_files WHERE id=?", (file_id,)
        ).fetchone()
    finally:
        con.close()
    if not row:
        abort(404)
    return send_file(resolve_upload(row["relative_path"]), as_attachment=False)
