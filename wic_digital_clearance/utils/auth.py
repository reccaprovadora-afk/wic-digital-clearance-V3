"""Session authentication and role guards."""
from functools import wraps
from flask import session, redirect, url_for, abort, flash, request, g

def current_user():
    return session.get("user")

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", role_slug="student", next=request.path))
        return view(*args, **kwargs)
    return wrapped

def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = session.get("user")
            if not user:
                abort(403)
            if user.get("role_slug") not in allowed_roles:
                abort(403)
            g.current_user = user
            return view(*args, **kwargs)
        return wrapped
    return decorator

def student_or_staff(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            abort(403)
        g.current_user = session["user"]
        return view(*args, **kwargs)
    return wrapped
