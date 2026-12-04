"""Flask application factory and local development entry point."""
from __future__ import annotations

import os
import sqlite3
from flask import Flask, render_template, jsonify, request
from werkzeug.exceptions import HTTPException

from config import Config
from db import init_db
from utils.security import install_csrf
from routes.auth import auth_bp
from routes.public import public_bp
from routes.student import student_bp
from routes.staff import teacher_bp, office_bp
from routes.cashier import cashier_bp
from routes.registrar import registrar_bp
from routes.admin import admin_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    init_db(app.config["DATABASE"])
    install_csrf(app)

    for blueprint in (public_bp, auth_bp, student_bp, teacher_bp, office_bp,
                      cashier_bp, registrar_bp, admin_bp):
        app.register_blueprint(blueprint)

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("errors.html", code=400, title="Bad Request",
                               message=getattr(error, "description", "The request could not be processed.")), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors.html", code=403, title="Access Denied",
                               message="You do not have permission to access this resource."), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors.html", code=404, title="Page Not Found",
                               message="The requested page could not be found."), 404

    @app.errorhandler(413)
    def too_large(error):
        return render_template("errors.html", code=413, title="File Too Large",
                               message="Uploads are limited to 5 MB."), 413

    @app.errorhandler(500)
    def server_error(error):
        app.logger.exception("Unhandled application error")
        return render_template("errors.html", code=500, title="Server Error",
                               message="An unexpected error occurred. Please try again."), 500

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        app.logger.exception("Database error")
        return render_template("errors.html", code=500, title="Database Error",
                               message="A database operation could not be completed."), 500

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "application": "WIC Digital Clearance"})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")),
            debug=os.environ.get("FLASK_DEBUG", "0") == "1")
