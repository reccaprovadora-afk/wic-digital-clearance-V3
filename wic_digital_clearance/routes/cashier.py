"""Cashier-only tuition ledger and document fee payment operations."""
from flask import Blueprint, request, redirect, url_for, flash, session
from utils.auth import roles_required
from services import post_tuition_entry, update_document_request

cashier_bp = Blueprint("cashier", __name__, url_prefix="/cashier")

@cashier_bp.get("/dashboard")
@roles_required("cashier")
def dashboard():
    from services import staff_dashboard
    filters = {key: request.args.get(key, "") for key in (
        "q","academic_level","course_strand","grade_year_level","section",
        "clearance_status","enrollment_status")}
    return __import__("flask").render_template("cashier.html",
        **staff_dashboard("cashier", filters, session["user"]["id"]), filters=filters)

@cashier_bp.post("/students/<int:student_id>/tuition")
@roles_required("cashier")
def tuition(student_id):
    try:
        post_tuition_entry(session["user"], student_id,
            request.form.get("entry_type", ""), request.form.get("description", ""),
            request.form.get("amount", "0"), request.form.get("reference_no", ""))
        flash("Tuition ledger entry posted.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("cashier.dashboard"))

@cashier_bp.post("/documents/<int:request_id>/payment")
@roles_required("cashier")
def document_payment(request_id):
    try:
        update_document_request(session["user"], request_id, "READY_FOR_RELEASE",
            receipt_no=request.form.get("official_receipt_no", ""))
        flash("Document fee payment recorded.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("cashier.dashboard"))
