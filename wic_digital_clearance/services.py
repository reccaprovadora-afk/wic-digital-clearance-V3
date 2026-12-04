"""Business services for WIC Digital Clearance and Documents Request Management.

Routes call these functions rather than embedding SQL. All SQL values are parameterized.
"""
from __future__ import annotations

import csv
import io
import secrets
import sqlite3
import uuid
from datetime import datetime
from functools import wraps
from flask import current_app, request, session, abort
from werkzeug.security import generate_password_hash

from db import connect_db, ROLE_SLUGS, CLEARANCE_STEPS
from utils.security import verify_password, hash_password

STAFF_ROLES = tuple(role for role in ROLE_SLUGS if role != "student")
OFFICE_ROLES = ("teacher", "cashier", "library", "academic_affairs", "processing",
                "guidance", "shs_coordinator", "school_admin", "registrar", "admin")
DOCUMENT_TYPES = ("Certificate of Grades", "Good Moral Character",
                  "Certificate of Enrollment", "Transcript of Records")


def now_text():
    return datetime.now().replace(microsecond=0).isoformat()


def db():
    return connect_db(current_app.config["DATABASE"])


def row_dict(row):
    return dict(row) if row is not None else None


def audit(action, entity_type="", entity_id=None, details=""):
    user = session.get("user") or {}
    con = db()
    try:
        con.execute(
            """INSERT INTO audit_logs
            (actor_user_id,action,entity_type,entity_id,details,ip_address,created_at)
            VALUES (?,?,?,?,?,?,?)""",
            (user.get("id"), action, entity_type, entity_id, details[:2000],
             request.headers.get("X-Forwarded-For", request.remote_addr or ""), now_text()),
        )
        con.commit()
    finally:
        con.close()


def authenticate(username, password, expected_role):
    con = db()
    try:
        user = con.execute(
            "SELECT * FROM users WHERE username=? OR student_id=?",
            (username.strip(), username.strip()),
        ).fetchone()
        if not user or not user["is_active"] or not verify_password(user["password_hash"], password):
            return None, "Invalid credentials or inactive account."
        if user["role_slug"] != expected_role:
            return None, "Role mismatch: this account is not authorized for the selected portal."
        record = {key: user[key] for key in (
            "id", "username", "role_slug", "student_id", "last_name",
            "first_name", "middle_name", "email"
        )}
        return record, None
    finally:
        con.close()


def get_role_name(role_slug):
    return ROLE_SLUGS.get(role_slug, "WIC Portal")


def request_password_reset(username, role_slug, contact_detail=""):
    if role_slug not in ROLE_SLUGS:
        raise ValueError("Select a valid portal.")
    if not username.strip():
        raise ValueError("Enter your account username or Student ID.")
    con = db()
    try:
        con.execute(
            """INSERT INTO password_reset_requests
            (username,role_slug,contact_detail,requested_at)
            VALUES (?,?,?,?)""",
            (username.strip(), role_slug, contact_detail.strip()[:180], now_text()),
        )
        con.commit()
    finally:
        con.close()


def get_student_for_user(user_id):
    con = db()
    try:
        return row_dict(con.execute(
            """SELECT s.*,u.student_id,u.first_name,u.middle_name,u.last_name,u.email,
            t.name AS term_name FROM students s JOIN users u ON u.id=s.user_id
            LEFT JOIN academic_terms t ON t.id=s.current_term_id WHERE s.user_id=?""",
            (user_id,),
        ).fetchone())
    finally:
        con.close()


def get_student_dashboard(user_id):
    student = get_student_for_user(user_id)
    if not student:
        abort(403)
    con = db()
    try:
        clearance = con.execute(
            """SELECT c.* FROM clearances c WHERE c.student_id=? AND c.term_id=?
            ORDER BY c.id DESC LIMIT 1""",
            (student["id"], student["current_term_id"]),
        ).fetchone()
        steps = []
        if clearance:
            steps = [dict(r) for r in con.execute(
                """SELECT cs.*,cp.name AS process_name FROM clearance_steps cs
                JOIN clearance_processes cp ON cp.id=cs.process_id
                WHERE cs.clearance_id=? ORDER BY cs.step_number""",
                (clearance["id"],),
            ).fetchall()]
        subjects = [dict(r) for r in con.execute(
            """SELECT su.subject_code,su.subject_title,su.units,su.section,
            su.schedule_room,tu.first_name AS teacher_first_name,tu.last_name AS teacher_last_name
            FROM student_subjects ss JOIN subjects su ON su.id=ss.subject_id
            JOIN users tu ON tu.id=su.teacher_user_id WHERE ss.student_id=? AND su.is_active=1""",
            (student["id"],),
        ).fetchall()]
        documents = [dict(r) for r in con.execute(
            "SELECT * FROM document_requests WHERE student_id=? ORDER BY requested_at DESC",
            (student["id"],),
        ).fetchall()]
        ledger = [dict(r) for r in con.execute(
            "SELECT * FROM tuition_ledger WHERE student_id=? ORDER BY posted_at DESC",
            (student["id"],),
        ).fetchall()]
        return {"student": student, "clearance": row_dict(clearance), "steps": steps,
                "subjects": subjects, "documents": documents, "ledger": ledger}
    finally:
        con.close()


def list_students(filters=None, include_all=False, teacher_user_id=None):
    """Staff list; student callers must use get_student_dashboard instead."""
    filters = filters or {}
    con = db()
    try:
        sql = """SELECT s.*,u.student_id,u.first_name,u.middle_name,u.last_name,
                 c.status AS clearance_status,c.id AS clearance_id,
                 (SELECT COUNT(*) FROM clearance_steps cs
                  WHERE cs.clearance_id=c.id AND cs.status='APPROVED') AS approved_steps
                 FROM students s JOIN users u ON u.id=s.user_id
                 LEFT JOIN clearances c ON c.student_id=s.id AND c.term_id=s.current_term_id
                 WHERE u.is_active=1"""
        params = []
        if teacher_user_id is not None:
            sql += """ AND EXISTS (SELECT 1 FROM student_subjects ss
                    JOIN subjects su ON su.id=ss.subject_id
                    WHERE ss.student_id=s.id AND su.teacher_user_id=?)"""
            params.append(teacher_user_id)
        for key, column in (
            ("academic_level", "s.academic_level"), ("course_strand", "s.course_strand"),
            ("grade_year_level", "s.grade_year_level"), ("section", "s.section"),
            ("clearance_status", "c.status"), ("enrollment_status", "s.enrollment_status"),
        ):
            value = filters.get(key)
            if value:
                sql += f" AND {column}=?"
                params.append(value)
        search = (filters.get("q") or "").strip()
        if search:
            sql += """ AND (u.student_id LIKE ? OR u.first_name LIKE ?
                     OR u.middle_name LIKE ? OR u.last_name LIKE ?)"""
            term = f"%{search}%"
            params.extend([term] * 4)
        sql += " ORDER BY u.last_name,u.first_name"
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


def _get_clearance_step(con, student_id, step_number):
    return con.execute(
        """SELECT cs.*,c.student_id,c.term_id,s.user_id,s.academic_level,
        cp.role_slug FROM clearance_steps cs
        JOIN clearances c ON c.id=cs.clearance_id
        JOIN students s ON s.id=c.student_id
        JOIN clearance_processes cp ON cp.id=cs.process_id
        WHERE c.student_id=? AND cs.step_number=? AND c.term_id=s.current_term_id
        ORDER BY c.id DESC LIMIT 1""",
        (student_id, step_number),
    ).fetchone()


def initiate_clearance(user_id, readiness_confirmed):
    if not readiness_confirmed:
        raise ValueError("Complete the readiness check before initiating clearance.")
    con = db()
    try:
        student = con.execute("SELECT * FROM students WHERE user_id=?", (user_id,)).fetchone()
        if not student:
            raise ValueError("Student record was not found.")
        term_id = student["current_term_id"]
        existing = con.execute(
            "SELECT id FROM clearances WHERE student_id=? AND term_id=?",
            (student["id"], term_id),
        ).fetchone()
        if existing:
            con.execute(
                "UPDATE clearances SET status='IN_PROGRESS',initiated_at=COALESCE(initiated_at,?),updated_at=? WHERE id=?",
                (now_text(), now_text(), existing["id"]),
            )
        else:
            clearance_id = con.execute(
                """INSERT INTO clearances(student_id,term_id,status,initiated_at,updated_at)
                VALUES (?,?,'IN_PROGRESS',?,?)""",
                (student["id"], term_id, now_text(), now_text()),
            ).lastrowid
            processes = con.execute(
                "SELECT * FROM clearance_processes WHERE is_enabled=1 ORDER BY step_number"
            ).fetchall()
            for process in processes:
                if process["academic_scope"] == "Both" or (
                    process["academic_scope"] == "SHS Only" and student["academic_level"] == "SHS"
                ) or (process["academic_scope"] == "College Only" and student["academic_level"] == "College"):
                    con.execute(
                        """INSERT INTO clearance_steps(clearance_id,process_id,step_number)
                        VALUES (?,?,?)""",
                        (clearance_id, process["id"], process["step_number"]),
                    )
        con.commit()
        audit("CLEARANCE_INITIATED", "student", student["id"])
    finally:
        con.close()


def teacher_student_ids(con, teacher_user_id):
    return {r["student_id"] for r in con.execute(
        """SELECT DISTINCT ss.student_id FROM student_subjects ss
        JOIN subjects su ON su.id=ss.subject_id
        WHERE su.teacher_user_id=? AND su.is_active=1""",
        (teacher_user_id,),
    ).fetchall()}


def create_teacher_request(teacher_user_id, student_ids, title, description, due_date=""):
    """Teacher requests are restricted to students on the teacher's active COR subjects."""
    if not title.strip() or not description.strip():
        raise ValueError("A request title and description are required.")
    ids = [int(x) for x in student_ids]
    con = db()
    try:
        allowed = teacher_student_ids(con, teacher_user_id)
        if not ids or any(student_id not in allowed for student_id in ids):
            raise PermissionError("You can only send requirements to students listed on your COR subjects.")
        # Teacher-originated requirement requests are recorded as advisories scoped to the cohort.
        # Individual student notifications are represented in the dedicated table below.
        con.execute("""CREATE TABLE IF NOT EXISTS teacher_requirement_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT, teacher_user_id INTEGER NOT NULL REFERENCES users(id),
            student_id INTEGER NOT NULL REFERENCES students(id), title TEXT NOT NULL,
            description TEXT NOT NULL, due_date TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'OPEN', created_at TEXT NOT NULL)""")
        for student_id in ids:
            con.execute(
                """INSERT INTO teacher_requirement_requests
                (teacher_user_id,student_id,title,description,due_date,created_at)
                VALUES (?,?,?,?,?,?)""",
                (teacher_user_id, student_id, title.strip(), description.strip(), due_date, now_text()),
            )
        con.commit()
        audit("TEACHER_REQUIREMENT_REQUEST_CREATED", "student", None, f"{len(ids)} students; {title}")
    finally:
        con.close()


def _authorize_step_actor(user, step):
    role = user["role_slug"]
    if role == "admin":
        return
    if step["role_slug"] != role:
        raise PermissionError("This clearance step is assigned to another office.")
    if role == "teacher":
        con = db()
        try:
            handled = teacher_student_ids(con, user["id"])
            if step["student_id"] not in handled:
                raise PermissionError("You are not assigned to this student's COR.")
        finally:
            con.close()


def act_on_clearance_step(user, student_id, step_number, action, remarks="", deficiency_tag=""):
    allowed_actions = {"approve", "return", "hold", "lift_hold", "override"}
    if action not in allowed_actions:
        raise ValueError("Invalid clearance action.")
    con = db()
    try:
        step = _get_clearance_step(con, student_id, step_number)
        if not step:
            raise ValueError("Clearance step not found.")
        if action == "override" and user["role_slug"] != "admin":
            raise PermissionError("Only Admin can override a clearance step.")
        if action != "override":
            _authorize_step_actor(user, step)
        if action == "approve":
            if step["status"] == "ON_HOLD":
                raise ValueError("Lift the clearance hold before approving.")
            con.execute(
                """UPDATE clearance_steps SET status='APPROVED',remarks=?,deficiency_tag='',
                hold_reason='',acted_by=?,acted_at=? WHERE id=?""",
                (remarks.strip(), user["id"], now_text(), step["id"]),
            )
        elif action == "return":
            if not remarks.strip() or not deficiency_tag.strip():
                raise ValueError("Return remarks and a deficiency tag are required.")
            con.execute(
                """UPDATE clearance_steps SET status='RETURNED',remarks=?,deficiency_tag=?,
                hold_reason='',acted_by=?,acted_at=? WHERE id=?""",
                (remarks.strip(), deficiency_tag.strip(), user["id"], now_text(), step["id"]),
            )
        elif action == "hold":
            if not remarks.strip():
                raise ValueError("A reason is required for a clearance hold.")
            con.execute(
                """UPDATE clearance_steps SET status='ON_HOLD',hold_reason=?,remarks=?,
                acted_by=?,acted_at=? WHERE id=?""",
                (remarks.strip(), remarks.strip(), user["id"], now_text(), step["id"]),
            )
        elif action == "lift_hold":
            if step["status"] != "ON_HOLD":
                raise ValueError("This step is not currently on hold.")
            con.execute(
                """UPDATE clearance_steps SET status='IN_REVIEW',hold_reason='',
                remarks=?,acted_by=?,acted_at=? WHERE id=?""",
                (remarks.strip(), user["id"], now_text(), step["id"]),
            )
        elif action == "override":
            con.execute(
                """UPDATE clearance_steps SET status='APPROVED',remarks=?,deficiency_tag='',
                hold_reason='',acted_by=?,acted_at=? WHERE id=?""",
                (("ADMIN OVERRIDE: " + remarks.strip())[:1000], user["id"], now_text(), step["id"]),
            )
        statuses = [r["status"] for r in con.execute(
            "SELECT status FROM clearance_steps WHERE clearance_id=(SELECT clearance_id FROM clearance_steps WHERE id=?)",
            (step["id"],),
        ).fetchall()]
        overall = "APPROVED" if statuses and all(s == "APPROVED" for s in statuses) else (
            "ON_HOLD" if "ON_HOLD" in statuses else "RETURNED" if "RETURNED" in statuses else "IN_PROGRESS"
        )
        con.execute(
            "UPDATE clearances SET status=?,updated_at=? WHERE id=(SELECT clearance_id FROM clearance_steps WHERE id=?)",
            (overall, now_text(), step["id"]),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    audit(f"CLEARANCE_{action.upper()}", "student", student_id, f"Step {step_number}: {remarks}")


def upload_clearance_file(user_id, student_id, step_number, upload_metadata):
    con = db()
    try:
        student = con.execute(
            "SELECT id,user_id FROM students WHERE id=?", (student_id,)
        ).fetchone()
        if not student or student["user_id"] != user_id:
            raise PermissionError("You can only upload files to your own clearance.")
        step = con.execute(
            """SELECT cs.id,cs.status FROM clearance_steps cs JOIN clearances c ON c.id=cs.clearance_id
            WHERE c.student_id=? AND cs.step_number=? AND c.term_id=(SELECT current_term_id FROM students WHERE id=?)""",
            (student_id, step_number, student_id),
        ).fetchone()
        if not step:
            raise ValueError("Clearance step not found.")
        if step["status"] == "ON_HOLD":
            raise ValueError("This clearance step is on hold.")
        con.execute("UPDATE clearance_files SET is_current=0 WHERE clearance_step_id=?", (step["id"],))
        con.execute(
            """INSERT INTO clearance_files
            (clearance_step_id,uploaded_by,original_filename,stored_filename,relative_path,
             mime_type,file_size,uploaded_at,is_current)
            VALUES (?,?,?,?,?,?,?,?,1)""",
            (step["id"], user_id, upload_metadata["original_filename"],
             upload_metadata["stored_filename"], upload_metadata["relative_path"],
             upload_metadata["mime_type"], upload_metadata["file_size"], now_text()),
        )
        if step["status"] == "RETURNED":
            con.execute(
                """UPDATE clearance_steps SET status='IN_REVIEW',remarks='',deficiency_tag=''
                WHERE id=?""", (step["id"],)
            )
        con.execute(
            "UPDATE clearances SET status='IN_PROGRESS',updated_at=? WHERE student_id=? AND term_id=(SELECT current_term_id FROM students WHERE id=?)",
            (now_text(), student_id, student_id),
        )
        con.commit()
    finally:
        con.close()
    audit("CLEARANCE_FILE_UPLOADED", "student", student_id, upload_metadata["original_filename"])


def list_step_files(student_id, step_number):
    con = db()
    try:
        return [dict(r) for r in con.execute(
            """SELECT f.* FROM clearance_files f JOIN clearance_steps cs ON cs.id=f.clearance_step_id
            JOIN clearances c ON c.id=cs.clearance_id
            WHERE c.student_id=? AND cs.step_number=? ORDER BY f.uploaded_at DESC""",
            (student_id, step_number),
        ).fetchall()]
    finally:
        con.close()


def create_document_request(user_id, document_type, purpose):
    if document_type not in DOCUMENT_TYPES or not purpose.strip():
        raise ValueError("Select a valid document and provide its purpose.")
    tracking = "DOC-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()
    con = db()
    try:
        student = con.execute("SELECT id FROM students WHERE user_id=?", (user_id,)).fetchone()
        if not student:
            raise PermissionError("Student record not found.")
        con.execute(
            """INSERT INTO document_requests
            (tracking_id,student_id,document_type,purpose,requested_at,updated_at)
            VALUES (?,?,?,?,?,?)""",
            (tracking, student["id"], document_type, purpose.strip(), now_text(), now_text()),
        )
        con.commit()
    finally:
        con.close()
    audit("DOCUMENT_REQUEST_CREATED", "document_request", None, tracking)
    return tracking


def update_document_request(user, request_id, status, remarks="", fee=None, receipt_no=None):
    allowed = {"SUBMITTED", "PROCESSING", "FOR_PAYMENT", "READY_FOR_RELEASE", "RELEASED", "RETURNED"}
    if user["role_slug"] not in ("registrar", "admin", "cashier"):
        raise PermissionError("You are not allowed to update document requests.")
    if status not in allowed:
        raise ValueError("Invalid document request status.")
    con = db()
    try:
        record = con.execute("SELECT * FROM document_requests WHERE id=?", (request_id,)).fetchone()
        if not record:
            raise ValueError("Document request not found.")
        if user["role_slug"] == "cashier":
            if status not in ("FOR_PAYMENT", "READY_FOR_RELEASE") or receipt_no is None:
                raise PermissionError("Cashier can only post document fee payment and receipt details.")
            con.execute(
                """UPDATE document_requests SET fee_paid=1,official_receipt_no=?,status='READY_FOR_RELEASE',
                updated_at=? WHERE id=?""",
                (receipt_no.strip(), now_text(), request_id),
            )
        else:
            con.execute(
                """UPDATE document_requests SET status=?,remarks=?,fee=COALESCE(?,fee),
                updated_at=?,released_at=CASE WHEN ?='RELEASED' THEN ? ELSE released_at END
                WHERE id=?""",
                (status, remarks.strip(), fee, now_text(), status, now_text(), request_id),
            )
        con.commit()
    finally:
        con.close()
    audit("DOCUMENT_REQUEST_UPDATED", "document_request", request_id, status)


def post_tuition_entry(user, student_id, entry_type, description, amount, reference_no=""):
    if user["role_slug"] != "cashier":
        raise PermissionError("Only Cashier can modify tuition balances and ledger entries.")
    if entry_type not in ("ASSESSMENT", "PAYMENT", "ADJUSTMENT"):
        raise ValueError("Invalid tuition ledger entry type.")
    amount = float(amount)
    if amount <= 0 or not description.strip():
        raise ValueError("Enter a positive amount and a description.")
    con = db()
    try:
        student = con.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        if not student:
            raise ValueError("Student not found.")
        delta = amount if entry_type in ("ASSESSMENT", "ADJUSTMENT") else -amount
        new_balance = round(student["tuition_balance"] + delta, 2)
        if new_balance < 0:
            raise ValueError("Payment exceeds the outstanding tuition balance.")
        con.execute(
            """INSERT INTO tuition_ledger
            (student_id,term_id,entry_type,description,amount,reference_no,posted_by,posted_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (student_id, student["current_term_id"], entry_type, description.strip(),
             amount, reference_no.strip(), user["id"], now_text()),
        )
        con.execute("UPDATE students SET tuition_balance=? WHERE id=?", (new_balance, student_id))
        con.commit()
    finally:
        con.close()
    audit("TUITION_LEDGER_POSTED", "student", student_id, f"{entry_type}: {amount:.2f}")


def registrar_enroll(user, student_id, remarks=""):
    if user["role_slug"] not in ("registrar", "admin"):
        raise PermissionError("Only Registrar can approve official enrollment.")
    con = db()
    try:
        student = con.execute("SELECT * FROM students WHERE id=?", (student_id,)).fetchone()
        if not student:
            raise ValueError("Student not found.")
        clearance = con.execute(
            "SELECT id FROM clearances WHERE student_id=? AND term_id=?",
            (student_id, student["current_term_id"]),
        ).fetchone()
        if not clearance:
            raise ValueError("The student has no active clearance record.")
        steps = con.execute(
            "SELECT status FROM clearance_steps WHERE clearance_id=?",
            (clearance["id"],),
        ).fetchall()
        if not steps or any(row["status"] != "APPROVED" for row in steps):
            raise ValueError("All required clearance steps must be approved before final enrollment.")
        code = "WIC-" + datetime.now().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:8].upper()
        con.execute(
            """UPDATE students SET enrollment_status='OFFICIALLY_ENROLLED',
            official_enrollment_at=?,verification_code=? WHERE id=?""",
            (now_text(), code, student_id),
        )
        con.execute("UPDATE clearances SET status='APPROVED',updated_at=? WHERE id=?",
                    (now_text(), clearance["id"]))
        con.commit()
    finally:
        con.close()
    audit("OFFICIAL_ENROLLMENT_APPROVED", "student", student_id, remarks)
    return code


def get_verification_record(code):
    con = db()
    try:
        return row_dict(con.execute(
            """SELECT s.verification_code,s.enrollment_status,s.official_enrollment_at,
            u.student_id,u.first_name,u.middle_name,u.last_name,s.academic_level,
            s.course_strand,s.grade_year_level,s.section,t.name AS term_name
            FROM students s JOIN users u ON u.id=s.user_id
            LEFT JOIN academic_terms t ON t.id=s.current_term_id
            WHERE s.verification_code=?""",
            (code,),
        ).fetchone())
    finally:
        con.close()


def admin_create_user(actor, data):
    if actor["role_slug"] != "admin":
        raise PermissionError("Only Admin can create accounts.")
    role = data.get("role_slug", "")
    if role not in ROLE_SLUGS:
        raise ValueError("Invalid account role.")
    required = ("username", "first_name", "last_name", "password")
    if any(not data.get(key, "").strip() for key in required):
        raise ValueError("Username, names, and password are required.")
    password_hash = hash_password(data["password"])
    con = db()
    try:
        user_id = con.execute(
            """INSERT INTO users(username,password_hash,role_slug,student_id,last_name,
            first_name,middle_name,email,is_active,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,1,?,?)""",
            (data["username"].strip(), password_hash, role,
             data.get("student_id", "").strip() or None, data["last_name"].strip(),
             data["first_name"].strip(), data.get("middle_name", "").strip(),
             data.get("email", "").strip(), now_text(), now_text()),
        ).lastrowid
        if role == "student":
            level = data.get("academic_level", "")
            course = data.get("course_strand", "")
            year = data.get("grade_year_level", "")
            section = data.get("section", "")
            if level not in ("SHS", "College") or not all((course, year, section)):
                raise ValueError("Student academic level, course, year, and section are required.")
            term = con.execute("SELECT id FROM academic_terms WHERE is_active=1 LIMIT 1").fetchone()
            if not term:
                raise ValueError("An active academic term is required.")
            con.execute(
                """INSERT INTO students(user_id,academic_level,course_strand,grade_year_level,
                section,current_term_id,created_at) VALUES (?,?,?,?,?,?,?)""",
                (user_id, level, course, year, section, term["id"], now_text()),
            )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    audit("ADMIN_USER_CREATED", "user", user_id, role)
    return user_id


def admin_update_user(actor, user_id, data):
    if actor["role_slug"] != "admin":
        raise PermissionError("Only Admin can edit account identity and passwords.")
    allowed = ("last_name", "first_name", "middle_name", "email", "is_active")
    updates, params = [], []
    for field in allowed:
        if field in data:
            updates.append(f"{field}=?")
            params.append(data[field])
    if data.get("password"):
        updates.append("password_hash=?")
        params.append(hash_password(data["password"]))
    if not updates:
        raise ValueError("No account changes were supplied.")
    updates.append("updated_at=?")
    params.extend([now_text(), user_id])
    con = db()
    try:
        cur = con.execute(f"UPDATE users SET {', '.join(updates)} WHERE id=?", params)
        if cur.rowcount != 1:
            raise ValueError("Account not found.")
        con.commit()
    finally:
        con.close()
    audit("ADMIN_USER_UPDATED", "user", user_id)


def admin_import_students(actor, csv_text):
    if actor["role_slug"] != "admin":
        raise PermissionError("Only Admin can import students.")
    reader = csv.DictReader(io.StringIO(csv_text))
    required = {"student_id", "last_name", "first_name", "academic_level",
                "course_strand", "grade_year_level", "section", "password"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValueError("CSV must include: " + ", ".join(sorted(required)))
    results = {"created": 0, "errors": []}
    for line, row in enumerate(reader, start=2):
        try:
            if row["academic_level"] not in ("SHS", "College"):
                raise ValueError("academic_level must be SHS or College")
            data = {
                "username": row["student_id"].strip(), "student_id": row["student_id"].strip(),
                "role_slug": "student", "last_name": row["last_name"].strip(),
                "first_name": row["first_name"].strip(), "middle_name": row.get("middle_name", "").strip(),
                "password": row["password"], "academic_level": row["academic_level"],
                "course_strand": row["course_strand"].strip(),
                "grade_year_level": row["grade_year_level"].strip(),
                "section": row["section"].strip(),
            }
            admin_create_user(actor, data)
            results["created"] += 1
        except Exception as exc:
            results["errors"].append({"row": line, "error": str(exc)})
    audit("ADMIN_STUDENT_CSV_IMPORT", "students", None, f"created={results['created']}; errors={len(results['errors'])}")
    return results


def staff_dashboard(role_slug, filters=None, user_id=None):
    filters = filters or {}
    if role_slug == "student":
        return get_student_dashboard(user_id)
    teacher_id = user_id if role_slug == "teacher" else None
    students = list_students(filters, teacher_user_id=teacher_id)
    con = db()
    try:
        kpis = {
            "total_students": len(students),
            "pending": sum(1 for s in students if s.get("clearance_status") not in ("APPROVED",)),
            "cleared": sum(1 for s in students if s.get("approved_steps", 0) == 8),
            "enrolled": sum(1 for s in students if s.get("enrollment_status") == "OFFICIALLY_ENROLLED"),
        }
        docs = []
        if role_slug in ("registrar", "admin", "cashier"):
            docs = [dict(r) for r in con.execute(
                """SELECT d.*,u.student_id,u.first_name,u.last_name FROM document_requests d
                JOIN students s ON s.id=d.student_id JOIN users u ON u.id=s.user_id
                ORDER BY d.requested_at DESC LIMIT 100""").fetchall()]
        file_sql = """SELECT f.id,f.original_filename,f.mime_type,f.uploaded_at,
            u.student_id,u.first_name,u.last_name,cs.step_number,cp.name AS process_name
            FROM clearance_files f
            JOIN clearance_steps cs ON cs.id=f.clearance_step_id
            JOIN clearance_processes cp ON cp.id=cs.process_id
            JOIN clearances c ON c.id=cs.clearance_id
            JOIN students s ON s.id=c.student_id
            JOIN users u ON u.id=s.user_id
            WHERE c.term_id=s.current_term_id"""
        file_params = []
        if teacher_id is not None:
            file_sql += """ AND EXISTS (SELECT 1 FROM student_subjects ss
                JOIN subjects su ON su.id=ss.subject_id
                WHERE ss.student_id=s.id AND su.teacher_user_id=?)"""
            file_params.append(teacher_id)
        file_sql += " ORDER BY f.uploaded_at DESC LIMIT 150"
        uploaded_files = [dict(r) for r in con.execute(file_sql, file_params).fetchall()]
        reset_requests = []
        accounts = []
        if role_slug == "admin":
            reset_requests = [dict(r) for r in con.execute(
                "SELECT * FROM password_reset_requests WHERE status='PENDING' ORDER BY requested_at").fetchall()]
            accounts = [dict(r) for r in con.execute(
                """SELECT id,username,student_id,role_slug,last_name,first_name,middle_name,
                email,is_active FROM users ORDER BY role_slug,last_name,first_name""").fetchall()]
        return {"students": students, "kpis": kpis, "documents": docs,
                "uploaded_files": uploaded_files, "reset_requests": reset_requests, "accounts": accounts,
                "role_name": get_role_name(role_slug)}
    finally:
        con.close()
