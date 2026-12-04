"""SQLite schema, initialization, and deterministic WIC demo data."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from datetime import datetime
from werkzeug.security import generate_password_hash
from config import Config

ROLE_SLUGS = {
    "student": "Student", "teacher": "Subject Teachers", "cashier": "Cashier",
    "library": "Libraries/Property Custodian", "academic_affairs": "Academic Affair Officer",
    "processing": "Processing Officer", "guidance": "Guidance Marketing Officer",
    "shs_coordinator": "Registrar SHS Coordinator", "school_admin": "School Administrator",
    "registrar": "Registrar", "admin": "Admin",
}
CLEARANCE_STEPS = [
    ("Subject Teachers", "teacher"), ("Cashier", "cashier"),
    ("Libraries/Property Custodian", "library"), ("Academic Affair Officer", "academic_affairs"),
    ("Processing Officer", "processing"), ("Guidance Marketing Officer", "guidance"),
    ("Registrar SHS Coordinator", "shs_coordinator"), ("School Administrator", "school_admin"),
]
COURSES = {"SHS": ["STEM", "ABM", "HUMSS", "TVL"], "College": ["BSIS", "BSIT", "BSBA", "BSED"]}
LEVELS = {"SHS": ["Grade 11", "Grade 12"], "College": ["1st Year", "2nd Year", "3rd Year", "4th Year"]}

def connect_db(database=None):
    path = database or Config.DATABASE
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=5000")
    return con

def _schema(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
      password_hash TEXT NOT NULL, role_slug TEXT NOT NULL CHECK(role_slug IN
      ('student','teacher','cashier','library','academic_affairs','processing','guidance',
       'shs_coordinator','school_admin','registrar','admin')),
      student_id TEXT UNIQUE, last_name TEXT NOT NULL, first_name TEXT NOT NULL,
      middle_name TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
      is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS academic_terms (
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
      academic_year TEXT NOT NULL, semester TEXT NOT NULL, starts_on TEXT NOT NULL,
      ends_on TEXT NOT NULL, enrollment_deadline TEXT NOT NULL,
      is_active INTEGER NOT NULL DEFAULT 0 CHECK(is_active IN (0,1)),
      is_archived INTEGER NOT NULL DEFAULT 0 CHECK(is_archived IN (0,1)), created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS students (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
      academic_level TEXT NOT NULL CHECK(academic_level IN ('SHS','College')),
      course_strand TEXT NOT NULL, grade_year_level TEXT NOT NULL, section TEXT NOT NULL,
      enrollment_status TEXT NOT NULL DEFAULT 'PENDING', official_enrollment_at TEXT,
      verification_code TEXT UNIQUE, current_term_id INTEGER REFERENCES academic_terms(id),
      tuition_balance REAL NOT NULL DEFAULT 0 CHECK(tuition_balance>=0), archived_at TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS subjects (
      id INTEGER PRIMARY KEY AUTOINCREMENT, subject_code TEXT NOT NULL, subject_title TEXT NOT NULL,
      units REAL NOT NULL DEFAULT 3, academic_level TEXT NOT NULL CHECK(academic_level IN ('SHS','College')),
      course_strand TEXT NOT NULL, grade_year_level TEXT NOT NULL, section TEXT NOT NULL,
      schedule_room TEXT NOT NULL, teacher_user_id INTEGER NOT NULL REFERENCES users(id),
      term_id INTEGER NOT NULL REFERENCES academic_terms(id), is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
      UNIQUE(subject_code,section,term_id));
    CREATE TABLE IF NOT EXISTS student_subjects (
      student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
      subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE, PRIMARY KEY(student_id,subject_id));
    CREATE TABLE IF NOT EXISTS clearance_processes (
      id INTEGER PRIMARY KEY AUTOINCREMENT, step_number INTEGER NOT NULL UNIQUE, name TEXT NOT NULL,
      role_slug TEXT NOT NULL, academic_scope TEXT NOT NULL CHECK(academic_scope IN ('Both','SHS Only','College Only')),
      is_enabled INTEGER NOT NULL DEFAULT 1 CHECK(is_enabled IN (0,1)), created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS clearances (
      id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
      term_id INTEGER NOT NULL REFERENCES academic_terms(id),
      status TEXT NOT NULL DEFAULT 'NOT_STARTED' CHECK(status IN ('NOT_STARTED','IN_PROGRESS','RETURNED','ON_HOLD','APPROVED')),
      initiated_at TEXT, updated_at TEXT NOT NULL, UNIQUE(student_id,term_id));
    CREATE TABLE IF NOT EXISTS clearance_steps (
      id INTEGER PRIMARY KEY AUTOINCREMENT, clearance_id INTEGER NOT NULL REFERENCES clearances(id) ON DELETE CASCADE,
      process_id INTEGER NOT NULL REFERENCES clearance_processes(id), step_number INTEGER NOT NULL,
      status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','IN_REVIEW','RETURNED','ON_HOLD','APPROVED','SKIPPED')),
      remarks TEXT NOT NULL DEFAULT '', deficiency_tag TEXT NOT NULL DEFAULT '', hold_reason TEXT NOT NULL DEFAULT '',
      acted_by INTEGER REFERENCES users(id), acted_at TEXT, UNIQUE(clearance_id,step_number));
    CREATE TABLE IF NOT EXISTS clearance_files (
      id INTEGER PRIMARY KEY AUTOINCREMENT, clearance_step_id INTEGER NOT NULL REFERENCES clearance_steps(id) ON DELETE CASCADE,
      uploaded_by INTEGER NOT NULL REFERENCES users(id), original_filename TEXT NOT NULL, stored_filename TEXT NOT NULL,
      relative_path TEXT NOT NULL, mime_type TEXT NOT NULL, file_size INTEGER NOT NULL CHECK(file_size BETWEEN 1 AND 5242880),
      uploaded_at TEXT NOT NULL, is_current INTEGER NOT NULL DEFAULT 1 CHECK(is_current IN (0,1)));
    CREATE TABLE IF NOT EXISTS document_requests (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tracking_id TEXT NOT NULL UNIQUE,
      student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
      document_type TEXT NOT NULL CHECK(document_type IN ('Certificate of Grades','Good Moral Character','Certificate of Enrollment','Transcript of Records')),
      purpose TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'SUBMITTED'
      CHECK(status IN ('SUBMITTED','PROCESSING','FOR_PAYMENT','READY_FOR_RELEASE','RELEASED','RETURNED')),
      fee REAL NOT NULL DEFAULT 0 CHECK(fee>=0), fee_paid INTEGER NOT NULL DEFAULT 0 CHECK(fee_paid IN (0,1)),
      official_receipt_no TEXT NOT NULL DEFAULT '', remarks TEXT NOT NULL DEFAULT '',
      requested_at TEXT NOT NULL, updated_at TEXT NOT NULL, released_at TEXT);
    CREATE TABLE IF NOT EXISTS tuition_ledger (
      id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
      term_id INTEGER NOT NULL REFERENCES academic_terms(id),
      entry_type TEXT NOT NULL CHECK(entry_type IN ('ASSESSMENT','PAYMENT','ADJUSTMENT')),
      description TEXT NOT NULL, amount REAL NOT NULL, reference_no TEXT NOT NULL DEFAULT '',
      posted_by INTEGER NOT NULL REFERENCES users(id), posted_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS password_reset_requests (
      id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, role_slug TEXT NOT NULL,
      contact_detail TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'PENDING'
      CHECK(status IN ('PENDING','COMPLETED','REJECTED')), requested_at TEXT NOT NULL,
      handled_by INTEGER REFERENCES users(id), handled_at TEXT, admin_note TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS advisories (
      id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL,
      audience TEXT NOT NULL DEFAULT 'All', posted_by INTEGER NOT NULL REFERENCES users(id),
      posted_at TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)));
    CREATE TABLE IF NOT EXISTS audit_logs (
      id INTEGER PRIMARY KEY AUTOINCREMENT, actor_user_id INTEGER REFERENCES users(id),
      action TEXT NOT NULL, entity_type TEXT NOT NULL DEFAULT '', entity_id INTEGER,
      details TEXT NOT NULL DEFAULT '', ip_address TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS system_settings (
      setting_key TEXT PRIMARY KEY, setting_value TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_users_role ON users(role_slug);
    CREATE INDEX IF NOT EXISTS idx_students_scope ON students(academic_level,course_strand,grade_year_level,section);
    CREATE INDEX IF NOT EXISTS idx_clearances_status ON clearances(status);
    CREATE INDEX IF NOT EXISTS idx_doc_student ON document_requests(student_id,status);
    CREATE INDEX IF NOT EXISTS idx_subject_teacher ON subjects(teacher_user_id,term_id);
    CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
    """)

def _seed(con):
    now = datetime.now().replace(microsecond=0).isoformat()
    password_hash = generate_password_hash("WicDemo@123")
    terms = [
      ("1st Semester AY 2026-2027","2026-2027","1st Semester","2026-06-01","2026-10-30","2026-09-15",1,0),
      ("2nd Semester AY 2025-2026 (Archived)","2025-2026","2nd Semester","2025-11-03","2026-03-31","2026-02-15",0,1)]
    for t in terms:
        con.execute("""INSERT OR IGNORE INTO academic_terms
        (name,academic_year,semester,starts_on,ends_on,enrollment_deadline,is_active,is_archived,created_at)
        VALUES (?,?,?,?,?,?,?,?,?)""", (*t,now))
    term_id = con.execute("SELECT id FROM academic_terms WHERE is_active=1 ORDER BY id LIMIT 1").fetchone()["id"]
    staff = [
      ("teacher.demo","teacher","Santos","Mika","L."),("cashier.demo","cashier","Reyes","Carlo","M."),
      ("library.demo","library","Dela Cruz","Ana","P."),("academic.demo","academic_affairs","Garcia","Ramon","T."),
      ("processing.demo","processing","Mendoza","Leah","C."),("guidance.demo","guidance","Torres","Nina","B."),
      ("shscoord.demo","shs_coordinator","Villanueva","Joel","R."),("schooladmin.demo","school_admin","Castillo","Irene","D."),
      ("registrar.demo","registrar","Aquino","Paolo","S."),("admin.demo","admin","Domingo","Alex","Q.")]
    for username,role,last,first,middle in staff:
        con.execute("""INSERT OR IGNORE INTO users
        (username,password_hash,role_slug,last_name,first_name,middle_name,email,is_active,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (username,password_hash,role,last,first,middle,username.replace(".","@")+".wic.edu.ph",1,now,now))
    teacher_id = con.execute("SELECT id FROM users WHERE username='teacher.demo'").fetchone()["id"]
    for n,(name,role) in enumerate(CLEARANCE_STEPS,1):
        con.execute("""INSERT OR IGNORE INTO clearance_processes
        (step_number,name,role_slug,academic_scope,is_enabled,created_at,updated_at)
        VALUES (?,?,?,'Both',1,?,?)""",(n,name,role,now,now))
    demos = [
      ("2026-001","Dela Cruz","Jamie","A.","SHS","STEM","Grade 11","STEM-11-A",15000,"NOT_STARTED"),
      ("2026-002","Garcia","Alex","B.","SHS","ABM","Grade 12","ABM-12-A",8200,"IN_PROGRESS"),
      ("2026-003","Ramos","Taylor","C.","SHS","HUMSS","Grade 11","HUMSS-11-A",4200,"RETURNED"),
      ("2026-004","Lim","Jordan","D.","SHS","TVL","Grade 12","TVL-12-A",0,"ON_HOLD"),
      ("2026-005","Santiago","Morgan","E.","College","BSIS","1st Year","BSIS-1-A",12000,"AWAIT_REGISTRAR"),
      ("2026-006","Navarro","Casey","F.","College","BSIT","2nd Year","BSIT-2-A",0,"OFFICIALLY_ENROLLED"),
      ("2026-007","Bautista","Riley","G.","College","BSBA","3rd Year","BSBA-3-A",6800,"IN_PROGRESS"),
      ("2026-008","Flores","Avery","H.","College","BSED","4th Year","BSED-4-A",2500,"IN_PROGRESS")]
    students = {}
    for sid,last,first,middle,level,course,year,section,balance,state in demos:
        con.execute("""INSERT OR IGNORE INTO users
        (username,password_hash,role_slug,student_id,last_name,first_name,middle_name,email,is_active,created_at,updated_at)
        VALUES (?,?, 'student',?,?,?,?,?,1,?,?)""",
        (sid,password_hash,sid,last,first,middle,sid.lower()+"@student.wic.edu.ph",now,now))
        uid = con.execute("SELECT id FROM users WHERE username=?",(sid,)).fetchone()["id"]
        con.execute("""INSERT OR IGNORE INTO students
        (user_id,academic_level,course_strand,grade_year_level,section,enrollment_status,current_term_id,tuition_balance,created_at)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (uid,level,course,year,section,"OFFICIALLY_ENROLLED" if state=="OFFICIALLY_ENROLLED" else "PENDING",term_id,balance,now))
        students[sid] = (con.execute("SELECT id FROM students WHERE user_id=?",(uid,)).fetchone()["id"],state,section)
    subjects = [
      ("ENG101","Academic English",3,"SHS","STEM","Grade 11","STEM-11-A","MWF 8:00-9:00 AM / Rm 201"),
      ("BUS201","Business Finance",3,"SHS","ABM","Grade 12","ABM-12-A","TTh 9:00-10:30 AM / Rm 203"),
      ("HUM110","Philippine Literature",3,"SHS","HUMSS","Grade 11","HUMSS-11-A","MWF 10:00-11:00 AM / Rm 204"),
      ("TVL120","Computer Systems Servicing",4,"SHS","TVL","Grade 12","TVL-12-A","TTh 1:00-3:00 PM / Lab 1"),
      ("IS101","Introduction to Information Systems",3,"College","BSIS","1st Year","BSIS-1-A","MWF 8:00-9:00 AM / Lab 2"),
      ("IT202","Data Structures",3,"College","BSIT","2nd Year","BSIT-2-A","TTh 10:00-11:30 AM / Lab 3"),
      ("BA301","Strategic Management",3,"College","BSBA","3rd Year","BSBA-3-A","MWF 1:00-2:00 PM / Rm 301"),
      ("ED401","Teaching Internship",6,"College","BSED","4th Year","BSED-4-A","F 8:00 AM-2:00 PM / Partner School")]
    section_subject = {}
    for code,title,units,level,course,year,section,schedule in subjects:
        con.execute("""INSERT OR IGNORE INTO subjects
        (subject_code,subject_title,units,academic_level,course_strand,grade_year_level,section,schedule_room,teacher_user_id,term_id,is_active)
        VALUES (?,?,?,?,?,?,?,?,?,?,1)""",(code,title,units,level,course,year,section,schedule,teacher_id,term_id))
        section_subject[section] = con.execute("SELECT id FROM subjects WHERE subject_code=? AND section=? AND term_id=?",(code,section,term_id)).fetchone()["id"]
    for sid,(student_pk,state,section) in students.items():
        con.execute("INSERT OR IGNORE INTO student_subjects(student_id,subject_id) VALUES (?,?)",(student_pk,section_subject[section]))
        con.execute("""INSERT OR IGNORE INTO clearances(student_id,term_id,status,initiated_at,updated_at)
        VALUES (?,?,?, ?,?)""",(student_pk,term_id,"NOT_STARTED" if state=="NOT_STARTED" else "IN_PROGRESS",None if state=="NOT_STARTED" else now,now))
        clearance_id = con.execute("SELECT id FROM clearances WHERE student_id=? AND term_id=?",(student_pk,term_id)).fetchone()["id"]
        for n in range(1,9):
            proc = con.execute("SELECT id FROM clearance_processes WHERE step_number=?",(n,)).fetchone()["id"]
            status,remarks,tag,hold,actor,acted = "PENDING","","","",None,None
            if state=="IN_PROGRESS" and n<3: status,actor,acted="APPROVED",teacher_id,now
            if state=="RETURNED" and n==2: status,remarks,tag="RETURNED","Please settle the remaining balance.","TUITION_BALANCE"
            if state=="ON_HOLD" and n==3: status,hold="ON_HOLD","Awaiting return of borrowed laboratory equipment."
            if state in ("AWAIT_REGISTRAR","OFFICIALLY_ENROLLED"): status,actor,acted="APPROVED",teacher_id,now
            con.execute("""INSERT OR IGNORE INTO clearance_steps
            (clearance_id,process_id,step_number,status,remarks,deficiency_tag,hold_reason,acted_by,acted_at)
            VALUES (?,?,?,?,?,?,?,?,?)""",(clearance_id,proc,n,status,remarks,tag,hold,actor,acted))
        if state=="OFFICIALLY_ENROLLED":
            con.execute("UPDATE students SET enrollment_status='OFFICIALLY_ENROLLED',official_enrollment_at=?,verification_code=? WHERE id=?",(now,f"WIC-{sid}-2026",student_pk))
            con.execute("UPDATE clearances SET status='APPROVED' WHERE id=?",(clearance_id,))
        con.execute("""INSERT OR IGNORE INTO tuition_ledger
        (student_id,term_id,entry_type,description,amount,reference_no,posted_by,posted_at)
        VALUES (?,?, 'ASSESSMENT','Demo tuition assessment',18000,?,?,?)""",(student_pk,term_id,f"ASSESS-{sid}",teacher_id,now))
    con.execute("""INSERT OR IGNORE INTO document_requests
    (tracking_id,student_id,document_type,purpose,status,fee,fee_paid,official_receipt_no,remarks,requested_at,updated_at)
    VALUES ('DOC-2026-0001',?,'Certificate of Enrollment','Scholarship application','READY_FOR_RELEASE',150,1,'OR-2026-001','Ready for pickup',?,?)""",
    (students["2026-006"][0],now,now))
    admin_id = con.execute("SELECT id FROM users WHERE username='admin.demo'").fetchone()["id"]
    con.execute("""INSERT OR IGNORE INTO advisories(title,body,audience,posted_by,posted_at,is_active)
    VALUES ('Welcome to the WIC Digital Portal','Use your assigned portal credentials. Keep your account password confidential.','All',?,?,1)""",(admin_id,now))
    con.execute("INSERT OR IGNORE INTO system_settings(setting_key,setting_value,updated_at) VALUES ('school_name','Winzelle International College (WIC) Inc.',?)",(now,))

def init_db(database=None):
    con = connect_db(database)
    try:
        _schema(con)
        _seed(con)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

if __name__ == "__main__":
    init_db()
    print("WIC database initialized:", Config.DATABASE)
