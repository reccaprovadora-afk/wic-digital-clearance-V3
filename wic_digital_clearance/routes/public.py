"""Public portal directory and enrollment verification."""
from flask import Blueprint, render_template, abort
from services import get_verification_record
from db import ROLE_SLUGS

public_bp = Blueprint("public", __name__)

@public_bp.get("/")
def directory():
    return render_template("portal_directory.html", roles=ROLE_SLUGS)

@public_bp.get("/verify/<code>")
def verify(code):
    record = get_verification_record(code)
    if not record:
        abort(404)
    return render_template("verify.html", record=record)
