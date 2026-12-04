"""Dynamic role-specific login, reset request, and logout routes."""
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from db import ROLE_SLUGS
from services import authenticate, request_password_reset, audit

auth_bp = Blueprint("auth", __name__)

@auth_bp.route("/login/<role_slug>", methods=["GET", "POST"])
def login(role_slug):
    if role_slug not in ROLE_SLUGS:
        abort(404)
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user, error = authenticate(username, password, role_slug)
        if user:
            session.clear()
            session["user"] = user
            session.permanent = True
            audit("LOGIN_SUCCESS", "user", user["id"], role_slug)
            destinations = {
                "student": "student.dashboard", "teacher": "teacher.dashboard",
                "cashier": "cashier.dashboard", "library": "office.dashboard",
                "academic_affairs": "office.dashboard", "processing": "office.dashboard",
                "guidance": "office.dashboard", "shs_coordinator": "office.dashboard",
                "school_admin": "office.dashboard", "registrar": "registrar.dashboard",
                "admin": "admin.dashboard",
            }
            return redirect(url_for(destinations[role_slug]))
        flash(error, "danger")
    return render_template("login.html", role_slug=role_slug,
                           role_name=ROLE_SLUGS[role_slug], error=error)

@auth_bp.post("/password-reset-request")
def password_reset():
    role_slug = request.form.get("role_slug", "")
    try:
        request_password_reset(request.form.get("username", ""),
                               role_slug, request.form.get("contact_detail", ""))
        flash("Your password reset request has been queued for the Admin.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("auth.login", role_slug=role_slug if role_slug in ROLE_SLUGS else "student"))

@auth_bp.post("/logout")
def logout():
    user = session.get("user")
    if user:
        audit("LOGOUT", "user", user.get("id"), user.get("role_slug", ""))
    session.clear()
    flash("You have been securely logged out.", "success")
    return redirect(url_for("public.directory"))
