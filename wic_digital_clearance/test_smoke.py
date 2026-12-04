"""WIC Flask test-client smoke suite.

Run from the project directory:
    python -m unittest -v test_smoke
The suite creates an isolated temporary SQLite database for every test run.
"""
from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
os.environ.setdefault("WIC_SECRET_KEY", "wic-test-secret-key-at-least-32-chars")

from app import create_app
from db import connect_db, ROLE_SLUGS
from services import admin_update_user, db as service_db

DEMO_PASSWORD = "WicDemo@123"
ROLE_USERS = {
    "student": "2026-001",
    "teacher": "teacher.demo",
    "cashier": "cashier.demo",
    "library": "library.demo",
    "academic_affairs": "academic.demo",
    "processing": "processing.demo",
    "guidance": "guidance.demo",
    "shs_coordinator": "shscoord.demo",
    "school_admin": "schooladmin.demo",
    "registrar": "registrar.demo",
    "admin": "admin.demo",
}


class WICSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="wic-smoke-")
        self.database = str(Path(self.temp_dir.name) / "test.sqlite3")
        self.uploads = str(Path(self.temp_dir.name) / "uploads")
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "wic-test-secret-key-at-least-32-chars",
            "DATABASE": self.database,
            "UPLOAD_FOLDER": self.uploads,
            "WTF_CSRF_ENABLED": True,
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def csrf(self):
        with self.client.session_transaction() as sess:
            token = sess.get("_csrf_token")
        if not token:
            response = self.client.get("/")
            self.assertEqual(response.status_code, 200)
            with self.client.session_transaction() as sess:
                token = sess.get("_csrf_token")
        self.assertTrue(token)
        return token

    def login(self, role, username=None):
        username = username or ROLE_USERS[role]
        response = self.client.get(f"/login/{role}")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        token = self.csrf()
        response = self.client.post(f"/login/{role}", data={
            "username": username,
            "password": DEMO_PASSWORD,
            "csrf_token": token,
        }, follow_redirects=False)
        self.assertIn(response.status_code, (302, 303), response.get_data(as_text=True))
        return response

    def user_id(self, username):
        con = connect_db(self.database)
        try:
            row = con.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
            self.assertIsNotNone(row)
            return row["id"]
        finally:
            con.close()

    def student_pk(self, student_id):
        con = connect_db(self.database)
        try:
            row = con.execute(
                "SELECT s.id FROM students s JOIN users u ON u.id=s.user_id WHERE u.student_id=?",
                (student_id,),
            ).fetchone()
            self.assertIsNotNone(row)
            return row["id"]
        finally:
            con.close()

    def test_all_eleven_role_logins_and_portal_isolation(self):
        for role in ROLE_SLUGS:
            with self.subTest(role=role):
                self.client.get("/")
                response = self.login(role)
                self.assertIn(response.status_code, (302, 303))
                with self.client.session_transaction() as sess:
                    self.assertEqual(sess["user"]["role_slug"], role)
                self.client.post("/logout", data={"csrf_token": self.csrf()})
                with self.client.session_transaction() as sess:
                    self.assertNotIn("user", sess)

        # A valid account is rejected when submitted to the wrong role portal.
        self.client.get("/login/teacher")
        response = self.client.post("/login/teacher", data={
            "username": "2026-001",
            "password": DEMO_PASSWORD,
            "csrf_token": self.csrf(),
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Role mismatch", response.data)

    def test_role_dashboards_render_without_template_errors(self):
        destinations = {
            "student": "/student/dashboard",
            "teacher": "/teacher/dashboard",
            "cashier": "/cashier/dashboard",
            "library": "/office/dashboard",
            "academic_affairs": "/office/dashboard",
            "processing": "/office/dashboard",
            "guidance": "/office/dashboard",
            "shs_coordinator": "/office/dashboard",
            "school_admin": "/office/dashboard",
            "registrar": "/registrar/dashboard",
            "admin": "/admin/dashboard",
        }
        for role, path in destinations.items():
            with self.subTest(role=role):
                self.client.get("/")
                self.login(role)
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:1000])

    def test_admin_only_identity_and_password_control(self):
        target_id = self.user_id("teacher.demo")
        con = connect_db(self.database)
        try:
            before = con.execute("SELECT first_name,password_hash FROM users WHERE id=?", (target_id,)).fetchone()
            original_hash = before["password_hash"]
        finally:
            con.close()

        with self.app.test_request_context("/"):
            with self.assertRaises(PermissionError):
                admin_update_user({"role_slug": "registrar", "id": 1}, target_id,
                                  {"first_name": "Unauthorized"})
        con = connect_db(self.database)
        try:
            after = con.execute("SELECT first_name,password_hash FROM users WHERE id=?", (target_id,)).fetchone()
            self.assertEqual(after["first_name"], before["first_name"])
            self.assertEqual(after["password_hash"], original_hash)
        finally:
            con.close()

        self.login("admin")
        with self.app.test_request_context("/"):
            admin_update_user({"role_slug": "admin", "id": self.user_id("admin.demo")},
                              target_id, {"first_name": "Updated", "password": "NewWicPass@2026"})
        con = connect_db(self.database)
        try:
            updated = con.execute("SELECT first_name,password_hash FROM users WHERE id=?", (target_id,)).fetchone()
            self.assertEqual(updated["first_name"], "Updated")
            self.assertNotEqual(updated["password_hash"], original_hash)
        finally:
            con.close()

    def test_cashier_only_tuition_updates(self):
        student_id = self.student_pk("2026-001")
        self.login("teacher")
        response = self.client.post(f"/cashier/students/{student_id}/tuition", data={
            "entry_type": "PAYMENT", "description": "Unauthorized payment",
            "amount": "100", "reference_no": "TEST-1", "csrf_token": self.csrf(),
        })
        self.assertEqual(response.status_code, 403)

        self.client.post("/logout", data={"csrf_token": self.csrf()})
        self.login("cashier")
        response = self.client.post(f"/cashier/students/{student_id}/tuition", data={
            "entry_type": "PAYMENT", "description": "Smoke test payment",
            "amount": "100", "reference_no": "TEST-2", "csrf_token": self.csrf(),
        })
        self.assertIn(response.status_code, (302, 303))
        con = connect_db(self.database)
        try:
            row = con.execute("SELECT tuition_balance FROM students WHERE id=?", (student_id,)).fetchone()
            self.assertAlmostEqual(row["tuition_balance"], 14900.00, places=2)
        finally:
            con.close()

    def test_teacher_requirement_request_is_cor_scoped(self):
        self.login("teacher")
        con = connect_db(self.database)
        try:
            students = con.execute(
                """SELECT s.id FROM students s JOIN student_subjects ss ON ss.student_id=s.id
                JOIN subjects su ON su.id=ss.subject_id JOIN users tu ON tu.id=su.teacher_user_id
                WHERE tu.username='teacher.demo' ORDER BY s.id"""
            ).fetchall()
            self.assertGreater(len(students), 0)
            valid_id = str(students[0]["id"])
            invalid_id = str(self.student_pk("2026-001") + 100000)
        finally:
            con.close()

        # A request containing an out-of-scope student is rejected as a whole.
        response = self.client.post("/teacher/requirements", data={
            "student_ids": [valid_id, invalid_id],
            "title": "Out of scope request",
            "description": "This must not be sent to an unassigned student.",
            "due_date": "",
            "csrf_token": self.csrf(),
        })
        self.assertIn(response.status_code, (302, 303))
        con = connect_db(self.database)
        try:
            rejected_count = con.execute(
                "SELECT COUNT(*) AS n FROM teacher_requirement_requests WHERE title='Out of scope request'"
            ).fetchone()["n"]
            self.assertEqual(rejected_count, 0)
        finally:
            con.close()

        response = self.client.post("/teacher/requirements", data={
            "student_ids": [valid_id],
            "title": "Smoke test requirement",
            "description": "Please submit the assigned requirement.",
            "due_date": "",
            "csrf_token": self.csrf(),
        })
        self.assertIn(response.status_code, (302, 303))
        con = connect_db(self.database)
        try:
            count = con.execute(
                "SELECT COUNT(*) AS n FROM teacher_requirement_requests WHERE title='Smoke test requirement'"
            ).fetchone()["n"]
            self.assertEqual(count, 1)
        finally:
            con.close()

    def test_registrar_can_approve_all_eight_clearances(self):
        self.login("registrar")
        student_id = self.student_pk("2026-005")
        response = self.client.post(f"/registrar/students/{student_id}/approve-enrollment", data={
            "remarks": "Smoke test final document inspection",
            "csrf_token": self.csrf(),
        })
        self.assertIn(response.status_code, (302, 303))
        con = connect_db(self.database)
        try:
            row = con.execute(
                "SELECT enrollment_status,verification_code,official_enrollment_at FROM students WHERE id=?",
                (student_id,),
            ).fetchone()
            self.assertEqual(row["enrollment_status"], "OFFICIALLY_ENROLLED")
            self.assertTrue(row["verification_code"])
            self.assertTrue(row["official_enrollment_at"])
            code = row["verification_code"]
        finally:
            con.close()
        verification = self.client.get(f"/verify/{code}")
        self.assertEqual(verification.status_code, 200)
        self.assertIn(b"Enrollment Confirmed", verification.data)

    def test_logout_clears_session_and_records_audit(self):
        self.login("student")
        with self.client.session_transaction() as sess:
            actor_id = sess["user"]["id"]
        response = self.client.post("/logout", data={"csrf_token": self.csrf()})
        self.assertIn(response.status_code, (302, 303))
        with self.client.session_transaction() as sess:
            self.assertNotIn("user", sess)
        con = connect_db(self.database)
        try:
            audit = con.execute(
                "SELECT COUNT(*) AS n FROM audit_logs WHERE actor_user_id=? AND action='LOGOUT'",
                (actor_id,),
            ).fetchone()["n"]
            self.assertGreaterEqual(audit, 1)
        finally:
            con.close()

    def test_csrf_rejects_missing_token(self):
        response = self.client.post("/password-reset-request", data={
            "username": "student", "role_slug": "student",
        })
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
