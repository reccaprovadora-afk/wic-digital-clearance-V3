# Winzelle International College (WIC) Digital Clearance System
## Setup & Credentials Guide

### 1. Requirements
- Python 3.10 or newer
- pip
- A modern browser
- No Node.js, React, or frontend build process is required

### 2. Run locally

From the project directory:

```bash
python -m venv .venv
```

Activate the environment:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux / GitHub Codespaces**
```bash
source .venv/bin/activate
```

Install dependencies and start the application:

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser. In GitHub Codespaces, use the forwarded port 5000 URL.

### 3. Demo accounts

All seeded accounts use this demo password:

```text
WicDemo@123
```

| Portal | Username / Student ID |
|---|---|
| Student | `2026-001` |
| Subject Teachers | `teacher.demo` |
| Cashier | `cashier.demo` |
| Libraries/Property Custodian | `library.demo` |
| Academic Affair Officer | `academic.demo` |
| Processing Officer | `processing.demo` |
| Guidance Marketing Officer | `guidance.demo` |
| Registrar SHS Coordinator | `shscoord.demo` |
| School Administrator | `schooladmin.demo` |
| Registrar | `registrar.demo` |
| Admin | `admin.demo` |

Use the matching portal for each account. The application rejects credentials submitted to a portal for a different role.

**Security warning:** These are demonstration credentials. Before production deployment, replace every demo password, configure a strong `WIC_SECRET_KEY`, use HTTPS, restrict access to the SQLite database and upload directory, and establish a verified backup/restore procedure.

### 4. Demo academic records
The database seeds SHS Grade 11 and Grade 12 (STEM, ABM, HUMSS, TVL), College 1st through 4th Year (BSIS, BSIT, BSBA, BSED), an active academic term, and an archived term. Sample states include not started, in progress, returned, on hold, all steps cleared awaiting Registrar, and officially enrolled.

### 5. Automated smoke tests

Install the project dependencies, then run:

```bash
python -m unittest -v test_smoke
```

The suite uses a temporary SQLite database and covers:
- All 11 role logins and role mismatch protection
- Rendering of role-specific dashboards
- Admin-only identity and password updates
- Cashier-only tuition ledger writes
- COR-scoped teacher requirement requests
- Registrar official enrollment approval and public verification
- Logout session clearing and audit logging
- CSRF rejection for a missing token

### 6. Configuration

The application reads these environment variables:

| Variable | Purpose |
|---|---|
| `WIC_SECRET_KEY` | Flask session signing secret |
| `WIC_DATABASE` | SQLite database path |
| `WIC_UPLOAD_FOLDER` | Uploaded file storage directory |
| `WIC_COOKIE_SECURE` | Set to `1` when served over HTTPS |
| `PORT` | HTTP port; defaults to `5000` |
| `FLASK_DEBUG` | Set to `1` for local debugging only |

Example Linux/macOS setup:

```bash
export WIC_SECRET_KEY='replace-with-a-long-random-secret'
export WIC_DATABASE="$PWD/instance/wic.sqlite3"
export WIC_UPLOAD_FOLDER="$PWD/uploads"
python app.py
```

The app initializes and seeds the configured database on first startup. Keep the database and uploads directory together in backups. The Admin dashboard provides a ZIP backup action.

### 7. File uploads and privacy
Allowed uploads are PDF, JPG, JPEG, and PNG. The application enforces a 5 MB request limit. Students can only access their own student dashboard and uploaded files. Staff access is restricted by role decorators; teacher workflow services further verify COR-linked student assignments. Cashier-only tuition write operations are guarded by both the route and service layer.

### 8. Operational notes
- The demo dataset and credentials are for local evaluation and capstone demonstration only.
- Use a production WSGI server and a hardened reverse proxy for real deployment; do not run Flask's development server as a public production service.
- Configure routine off-host backups and test restoration.
- Confirm school policies, document fees, retention periods, and signatory assignments with WIC before real use.
