"""CSRF, password, and request-security helpers."""
import hmac
import secrets
from functools import wraps
from flask import session, request, abort
from werkzeug.security import check_password_hash, generate_password_hash

def hash_password(password):
    if not isinstance(password,str) or len(password)<10:
        raise ValueError("Passwords must contain at least 10 characters.")
    return generate_password_hash(password)

def verify_password(password_hash,password):
    return check_password_hash(password_hash,password)

def csrf_token():
    token=session.get("_csrf_token")
    if not token:
        token=secrets.token_urlsafe(32)
        session["_csrf_token"]=token
    return token

def validate_csrf(token):
    expected=session.get("_csrf_token","")
    return bool(expected and token and hmac.compare_digest(expected,token))

def csrf_protect(view):
    @wraps(view)
    def wrapped(*args,**kwargs):
        if request.method in {"POST","PUT","PATCH","DELETE"}:
            submitted=request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not validate_csrf(submitted):
                abort(400,description="The security token is missing or invalid. Refresh and try again.")
        return view(*args,**kwargs)
    return wrapped

def install_csrf(app):
    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token":csrf_token}
    @app.before_request
    def protect_unsafe_requests():
        if request.method in {"POST","PUT","PATCH","DELETE"}:
            submitted=request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not validate_csrf(submitted):
                abort(400,description="The security token is missing or invalid. Refresh and try again.")
