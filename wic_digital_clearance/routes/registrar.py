"""Registrar final inspection and official enrollment."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from utils.auth import roles_required
from services import staff_dashboard, registrar_enroll, update_document_request

registrar_bp = Blueprint("registrar", __name__, url_prefix="/registrar")

@registrar_bp.get("/dashboard")
@roles_required("registrar")
def dashboard():
    filters = {key: request.args.get(key, "") for key in (
        "q","academic_level","course_strand","grade_year_level","section",
        "clearance_status","enrollment_status")}
    return render_template("registrar.html",
        **staff_dashboard("registrar", filters, session["user"]["id"]), filters=filters)

@registrar_bp.post("/students/<int:student_id>/approve-enrollment")
@roles_required("registrar")
def approve_enrollment(student_id):
    try:
        code = registrar_enroll(session["user"], student_id, request.form.get("remarks", ""))
        flash(f"Official enrollment approved. Verification code: {code}", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("registrar.dashboard"))

@registrar_bp.post("/documents/<int:request_id>/status")
@roles_required("registrar")
def document_status(request_id):
    try:
        update_document_request(session["user"], request_id,
            request.form.get("status", ""), request.form.get("remarks", ""),
            request.form.get("fee") or None)
        flash("Document request updated.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("registrar.dashboard"))
