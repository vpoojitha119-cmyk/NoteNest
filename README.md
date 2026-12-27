# NoteNest – Student Notes Sharing Platform

**NoteNest** is a complete, modern, responsive full-stack web application built with **Flask**, **MySQL**, **Bootstrap 5**, **HTML5/CSS3**, and **JavaScript**. It enables college students to register, log in, upload PDF lecture notes, browse/search/filter study materials, preview and download PDFs, bookmark favorites, manage uploads, and moderate content via an Admin Dashboard.

---

## Features & Modules

1. **Home Page (`/`)** – Hero section with quick search, live MySQL statistics ribbon, features overview, popular subjects, latest shared notes, and call-to-action banner.
2. **Authentication (`/register`, `/login`, `/logout`, `/profile`)** – Secure Flask sessions, `scrypt` password hashing via Werkzeug, password strength & email validation, CSRF protection on every state-changing request, profile editing, and password change.
3. **Student Dashboard (`/dashboard`)** – Live statistics cards, recent uploads table, subject distribution bars, trending notes, and recently downloaded history.
4. **Upload Notes (`/upload`)** – Drag-and-drop PDF uploader with title, description, subject (with custom subject support), semester (1–8), client + server PDF validation (extension, MIME type, `%PDF-` magic bytes, size limit, UUID filename).
5. **Browse & Search (`/browse`)** – Keyword search across titles, descriptions, subjects, and authors; filtering by subject & semester; sorting by newest, most downloaded, oldest, or title; pagination.
6. **Note Detail & PDF Preview (`/notes/<id>`)** – Embedded inline PDF previewer, download button with counter & analytics logging, AJAX favorite toggle, related notes, and inappropriate content reporting.
7. **My Uploads (`/my-uploads`)** – Searchable management table with storage/download totals, edit details or replace PDF (`/notes/<id>/edit`), preview, download, and delete confirmation modal.
8. **Favorites (`/favorites`)** – Personal revision list with instant AJAX toggle and smooth card removal.
9. **Admin Dashboard (`/admin`, `/admin/users`, `/admin/notes`)** – Overview metrics, pending content reports queue, user management (search, filter, suspend/activate, promote/demote role, delete with PDF cleanup), and note moderation (hide/restore/permanently remove).

---

## Project Structure

```text
NoteNest/
├── app.py                     # Entry point
├── config.py                  # App & MySQL configuration
├── requirements.txt           # Python dependencies
├── .env.example               # Sample environment variables
├── database/
│   ├── schema.sql             # MySQL schema + default subjects
│   └── seed.py                # Generates real PDFs + seeds sample data
├── notenest/
│   ├── __init__.py            # Flask factory, filters, CLI commands, error handlers
│   ├── db.py                  # PyMySQL helper & schema initializer
│   ├── auth_utils.py          # Password hashing, CSRF, route decorators
│   ├── file_utils.py          # Strict PDF validation & safe file storage
│   ├── routes/
│   │   ├── main.py            # Home, browse, search, note detail
│   │   ├── auth.py            # Register, login, logout, profile
│   │   ├── notes.py           # Dashboard, upload, edit, delete, download, favorites, report
│   │   └── admin.py           # Admin dashboard, users, moderation
│   └── templates/             # Responsive Jinja2 HTML templates
├── static/
│   ├── css/style.css          # Custom modern design system
│   ├── js/main.js             # Sidebar, drag-drop PDF validator, AJAX favorites, modals
│   └── img/favicon.svg        # Brand icon
├── uploads/                   # Uploaded PDF files (gitignored)
└── tests/
    └── test_app.py            # Automated unit & integration tests
```

---

## Installation & Setup Instructions

### 1. Prerequisites
- **Python 3.10+** (tested on Python 3.14)
- **MySQL Server 8.0+** (running locally or remotely)

### 2. Create a Virtual Environment & Install Dependencies
```powershell
cd NoteNest
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and update your MySQL credentials:
```powershell
copy .env.example .env
```
Edit `.env`:
```env
FLASK_ENV=development
SECRET_KEY=your-long-random-secret-key
MAX_UPLOAD_MB=16

DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=notenest_db

ADMIN_EMAIL=admin@notenest.edu
ADMIN_PASSWORD=Admin@123
```

### 4. Initialize the MySQL Database
**Option A – Using the Flask CLI (recommended):**
```powershell
flask init-db
```

**Option B – Running SQL directly in MySQL Workbench / CLI:**
```powershell
mysql -u root -p < database/schema.sql
```

### 5. Seed Demonstration Data (Optional)
This creates 1 Admin, 3 Student accounts, 8 genuine downloadable PDF study notes in `uploads/`, favorites, download logs, and 1 sample pending report:
```powershell
flask seed-db
```

#### Demo Accounts (after running `flask seed-db`)
| Role    | Email                   | Password       |
|---------|-------------------------|----------------|
| Admin   | `admin@notenest.edu`    | `Admin@123`    |
| Student | `priya@notenest.edu`    | `Student@123`  |
| Student | `aarav@notenest.edu`    | `Student@123`  |
| Student | `rohan@notenest.edu`    | `Student@123`  |

### 6. Run the Application
```powershell
python app.py
```
Open your browser and visit: **http://127.0.0.1:5000**

---

## Running Automated Tests
```powershell
python -m unittest tests/test_app.py -v
```

---

## Security Highlights
- **Secure Password Hashing:** Uses Werkzeug `scrypt` salted password hashes.
- **CSRF Protection:** Session-backed CSRF token validated via `hmac.compare_digest` on all state-changing routes and AJAX requests.
- **SQL Injection Prevention:** Every MySQL query uses parameterized placeholders (`%s`).
- **Strict PDF Upload Validation:** Checks `.pdf` extension, MIME type, non-empty size, max size limit, and binary `%PDF-` magic header. Stored with UUID filenames and path-traversal guards.
- **Session Hardening:** `HttpOnly` and `SameSite=Lax` cookies; safe relative redirects; immediate session invalidation if an admin suspends an account.
## 🌐 Live Demo

**Try NoteNest here:** [https://notenest-sb6z.onrender.com](https://notenest-sb6z.onrender.com)

Explore the Student Notes Sharing Platform live!
