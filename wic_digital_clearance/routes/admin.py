"""Admin-only account administration, import, backup, and demo reset."""
import csv
import io
import sqlite3
import zipfile
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app, send_file, abort
from utils.auth import roles_required
from services import (staff_dashboard, admin_create_user, admin_update_user,
                      admin_import_students, db, audit, now_text)
from db import init_db

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

@admin_bp.get("/dashboard")
@roles_required("admin")
def dashboard():
    filters = {key: request.args.get(key, "") for key in (
        "q","academic_level","course_strand","grade_year_level","section",
        "clearance_status","enrollment_status")}
    return render_template("admin.html",
        **staff_dashboard("admin", filters, session["user"]["id"]), filters=filters)

@admin_bp.post("/users")
@roles_required("admin")
def create_user():
    try:
        user_id = admin_create_user(session["user"], request.form.to_dict())
        flash(f"Account created (ID {user_id}).", "success")
    except (ValueError, PermissionError, sqlite3.IntegrityError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/users/<int:user_id>/update")
@roles_required("admin")
def update_user(user_id):
    data = request.form.to_dict()
    if "is_active" in data:
        data["is_active"] = 1 if data["is_active"] == "1" else 0
    try:
        admin_update_user(session["user"], user_id, data)
        flash("Account updated.", "success")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.dashboard"))

@admin_bp.post("/students/import")
@roles_required("admin")
def import_students():
    upload = request.files.get("csv_file")
    if not upload:
        flash("Choose a CSV file.", "danger")
        return redirect(url_for("admin.dashboard"))
    try:
        result = admin_import_students(session["user"], upload.stream.read().decode("utf-8-sig"))
        flash(f"Imported {result['created']} students; {len(result['errors'])} row errors.", "success")
        session["csv_import_errors"] = result["errors"]
    except (ValueError, UnicodeDecodeError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.dashboard"))

@admin_bp.get("/backup")
@roles_required("admin")
def backup():
    db_path = Path(current_app.config["DATABASE"])
    if not db_path.exists():
        abort(404)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(db_path, "wic.sqlite3")
        upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
        if upload_dir.exists():
            for path in upload_dir.rglob("*"):
                if path.is_file():
                    archive.write(path, "uploads/" + str(path.relative_to(upload_dir)))
    output.seek(0)
    audit("SYSTEM_BACKUP_CREATED", "system")
    return send_file(output, mimetype="application/zip", as_attachment=True,
                     download_name="wic-system-backup.zip")

@admin_bp.post("/demo-reset")
@roles_required("admin")
def demo_reset():
    if request.form.get("confirm_text") != "RESET DEMO DATA":
        flash("Confirmation text did not match. Demo reset was not performed.", "danger")
        return redirect(url_for("admin.dashboard"))
    db_path = current_app.config["DATABASE"]
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys=OFF")
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            con.execute(f'DELETE FROM "{table}"')
        con.commit()
    finally:
        con.close()
    init_db(db_path)
    session.clear()
    return redirect(url_for("public.directory"))
