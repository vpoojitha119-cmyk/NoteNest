"""Automated test suite for NoteNest.

Tests core utilities (PDF validation, auth, CSRF, password hashing) as well as
end-to-end HTTP flows across public, student, and admin blueprints using a
lightweight in-memory database fake so tests run reliably even before MySQL
credentials are entered in .env.
"""

import io
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from config import TestingConfig
from notenest import create_app
from notenest.auth_utils import (
    hash_password,
    is_strong_password,
    is_valid_email,
    safe_redirect_target,
    verify_password,
)
from notenest.file_utils import format_file_size, resolve_upload_path, validate_and_save_pdf
from werkzeug.datastructures import FileStorage


VALID_PDF_BYTES = (
    b"%PDF-1.4\n"
    b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
    b"2 0 obj<< /Type /Pages /Kids [] /Count 0 >>endobj\n"
    b"%%EOF\n"
)


class FakeDB:
    """In-memory relational simulator matching NoteNest's query helpers."""

    def __init__(self):
        self.reset()

    def reset(self):
        now = datetime.now()
        self.users = [
            {
                "id": 1,
                "full_name": "Admin User",
                "email": "admin@notenest.edu",
                "password_hash": hash_password("Admin@123"),
                "role": "admin",
                "department": "Administration",
                "semester": 8,
                "bio": "Admin",
                "is_active": 1,
                "created_at": now,
            },
            {
                "id": 2,
                "full_name": "Priya Sharma",
                "email": "priya@notenest.edu",
                "password_hash": hash_password("Student@123"),
                "role": "student",
                "department": "Computer Science",
                "semester": 5,
                "bio": "",
                "is_active": 1,
                "created_at": now,
            },
        ]
        self.subjects = ["Data Structures & Algorithms", "Database Management Systems", "Operating Systems"]
        self.notes = []
        self.favorites = set()
        self.download_logs = []
        self.reports = []
        self._next_user = 3
        self._next_note = 1
        self._next_report = 1

    def _enrich_note(self, n, viewer_id=-1):
        author = next((u for u in self.users if u["id"] == n["user_id"]), {})
        fav_count = sum(1 for (uid, nid) in self.favorites if nid == n["id"])
        rep_count = sum(1 for r in self.reports if r["note_id"] == n["id"] and r["status"] == "pending")
        return {
            **n,
            "author_id": author.get("id"),
            "author_name": author.get("full_name", "Unknown"),
            "author_email": author.get("email", ""),
            "author_department": author.get("department", ""),
            "author_semester": author.get("semester", 1),
            "favorite_count": fav_count,
            "is_favorited": 1 if (viewer_id, n["id"]) in self.favorites else 0,
            "pending_reports_count": rep_count,
        }

    def query_one(self, sql, params=()):
        s = " ".join(sql.split()).lower()
        if "from users where id = %s" in s:
            return next((dict(u) for u in self.users if u["id"] == params[0]), None)
        if "from users where email = %s" in s:
            return next((dict(u) for u in self.users if u["email"] == params[0]), None)
        if "select count(*) as total from notes" in s:
            rows = [n for n in self.notes if n["is_approved"] == 1]
            return {"total": len(rows)}
        if "select count(*) as cnt from favorites" in s:
            return {"cnt": sum(1 for (u, n) in self.favorites if n == params[0])}
        if "as notes," in s and "as students," in s:
            return {
                "notes": sum(1 for n in self.notes if n["is_approved"] == 1),
                "students": sum(1 for u in self.users if u["role"] == "student" and u["is_active"] == 1),
                "downloads": sum(n["download_count"] for n in self.notes if n["is_approved"] == 1),
                "subjects": len({n["subject"] for n in self.notes if n["is_approved"] == 1}),
            }
        if "as my_uploads" in s:
            uid = params[0]
            return {
                "my_uploads": sum(1 for n in self.notes if n["user_id"] == uid),
                "my_downloads_received": sum(n["download_count"] for n in self.notes if n["user_id"] == uid),
                "my_favorites": sum(1 for (u, _) in self.favorites if u == uid),
                "downloads_made": sum(1 for d in self.download_logs if d["user_id"] == uid),
                "total_platform_notes": sum(1 for n in self.notes if n["is_approved"] == 1),
            }
        if "as uploaded_count" in s:
            uid = params[0]
            return {
                "uploaded_count": sum(1 for n in self.notes if n["user_id"] == uid),
                "total_downloads": sum(n["download_count"] for n in self.notes if n["user_id"] == uid),
                "favorites_count": sum(1 for (u, _) in self.favorites if u == uid),
            }
        if "as total_size" in s and "from notes where user_id = %s" in s:
            uid = params[0]
            mine = [n for n in self.notes if n["user_id"] == uid]
            return {
                "count": len(mine),
                "downloads": sum(n["download_count"] for n in mine),
                "total_size": sum(n["file_size"] for n in mine),
            }
        if "as total_users" in s:
            return {
                "total_users": len(self.users),
                "active_students": sum(1 for u in self.users if u["role"] == "student" and u["is_active"]),
                "suspended_users": sum(1 for u in self.users if not u["is_active"]),
                "total_notes": len(self.notes),
                "hidden_notes": sum(1 for n in self.notes if not n["is_approved"]),
                "total_downloads": sum(n["download_count"] for n in self.notes),
                "pending_reports": sum(1 for r in self.reports if r["status"] == "pending"),
            }
        if "from notes n join users u" in s and "where n.id = %s" in s:
            viewer_id, note_id = params
            n = next((x for x in self.notes if x["id"] == note_id), None)
            return self._enrich_note(n, viewer_id) if n else None
        if "from notes where id = %s" in s:
            note_id = params[0]
            n = next((x for x in self.notes if x["id"] == note_id), None)
            if not n:
                return None
            if "is_approved = 1" in s and not n["is_approved"]:
                return None
            return dict(n)
        if "from favorites where user_id = %s and note_id = %s" in s:
            uid, nid = params
            return {"id": 1} if (uid, nid) in self.favorites else None
        if "from note_reports where note_id = %s and reporter_id = %s" in s:
            nid, uid = params
            r = next((x for x in self.reports if x["note_id"] == nid and x["reporter_id"] == uid and x["status"] == "pending"), None)
            return dict(r) if r else None
        if "from note_reports where id = %s" in s:
            r = next((x for x in self.reports if x["id"] == params[0]), None)
            return dict(r) if r else None
        return None

    def query_all(self, sql, params=()):
        s = " ".join(sql.split()).lower()
        if "from notes n join users u" in s:
            viewer_id = params[0] if params else -1
            items = [self._enrich_note(n, viewer_id) for n in self.notes]
            if "where n.is_approved = 1" in s:
                items = [x for x in items if x["is_approved"] == 1]
            if "n.subject = %s and n.id <> %s" in s:
                items = [x for x in items if x["subject"] == params[0] and x["id"] != params[1] and x["is_approved"] == 1]
            return items
        if "from favorites f join notes n" in s:
            uid = params[0]
            out = []
            for (fuid, nid) in self.favorites:
                if fuid == uid:
                    n = next((x for x in self.notes if x["id"] == nid and x["is_approved"] == 1), None)
                    if n:
                        enriched = self._enrich_note(n, uid)
                        enriched["favorited_at"] = datetime.now()
                        out.append(enriched)
            return out
        if "from notes where user_id = %s" in s or "from notes n where n.user_id = %s" in s:
            uid = params[0]
            return [self._enrich_note(n, uid) for n in self.notes if n["user_id"] == uid]
        if "from users u" in s:
            out = []
            for u in self.users:
                nc = sum(1 for n in self.notes if n["user_id"] == u["id"])
                dl = sum(n["download_count"] for n in self.notes if n["user_id"] == u["id"])
                out.append({**u, "notes_count": nc, "total_downloads": dl})
            return out
        if "from note_reports r" in s:
            return []
        if "from download_logs dl" in s:
            return []
        if "group by subject" in s:
            counts = {}
            for n in self.notes:
                if n["is_approved"]:
                    counts.setdefault(n["subject"], {"subject": n["subject"], "note_count": 0, "total_downloads": 0, "downloads": 0})
                    counts[n["subject"]]["note_count"] += 1
                    counts[n["subject"]]["total_downloads"] += n["download_count"]
                    counts[n["subject"]]["downloads"] += n["download_count"]
            return list(counts.values())
        return []

    def execute(self, sql, params=()):
        s = " ".join(sql.split()).lower()
        if s.startswith("insert into users"):
            uid = self._next_user
            self._next_user += 1
            self.users.append(
                {
                    "id": uid,
                    "full_name": params[0],
                    "email": params[1],
                    "password_hash": params[2],
                    "role": "student",
                    "department": params[3],
                    "semester": params[4],
                    "bio": "",
                    "is_active": 1,
                    "created_at": datetime.now(),
                }
            )
            return uid
        if s.startswith("insert ignore into subjects"):
            if params[0] not in self.subjects:
                self.subjects.append(params[0])
            return 1
        if s.startswith("insert into notes"):
            nid = self._next_note
            self._next_note += 1
            now = datetime.now()
            self.notes.append(
                {
                    "id": nid,
                    "user_id": params[0],
                    "title": params[1],
                    "description": params[2],
                    "subject": params[3],
                    "semester": params[4],
                    "file_name": params[5],
                    "original_filename": params[6],
                    "file_size": params[7],
                    "download_count": 0,
                    "is_approved": 1,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            return nid
        if s.startswith("update notes set download_count"):
            for n in self.notes:
                if n["id"] == params[0]:
                    n["download_count"] += 1
            return 1
        if s.startswith("update notes set title"):
            for n in self.notes:
                if n["id"] == params[7]:
                    n.update(
                        {
                            "title": params[0],
                            "description": params[1],
                            "subject": params[2],
                            "semester": params[3],
                            "file_name": params[4],
                            "original_filename": params[5],
                            "file_size": params[6],
                            "updated_at": datetime.now(),
                        }
                    )
            return 1
        if s.startswith("update notes set is_approved"):
            for n in self.notes:
                if n["id"] == params[1]:
                    n["is_approved"] = params[0]
            return 1
        if s.startswith("delete from notes where id = %s"):
            self.notes = [n for n in self.notes if n["id"] != params[0]]
            self.favorites = {(u, n) for (u, n) in self.favorites if n != params[0]}
            return 1
        if s.startswith("insert ignore into favorites"):
            self.favorites.add((params[0], params[1]))
            return 1
        if s.startswith("delete from favorites where id = %s"):
            return 1
        if s.startswith("insert into download_logs"):
            self.download_logs.append({"note_id": params[0], "user_id": params[1]})
            return 1
        if s.startswith("insert into note_reports"):
            rid = self._next_report
            self._next_report += 1
            self.reports.append(
                {
                    "id": rid,
                    "note_id": params[0],
                    "reporter_id": params[1],
                    "reason": params[2],
                    "status": "pending",
                }
            )
            return rid
        if s.startswith("update users set is_active"):
            for u in self.users:
                if u["id"] == params[1]:
                    u["is_active"] = params[0]
            return 1
        if s.startswith("update users set role"):
            for u in self.users:
                if u["id"] == params[1]:
                    u["role"] = params[0]
            return 1
        if s.startswith("delete from users where id = %s"):
            self.users = [u for u in self.users if u["id"] != params[0]]
            self.notes = [n for n in self.notes if n["user_id"] != params[0]]
            return 1
        return 1


def extract_csrf(html_bytes: bytes) -> str:
    text = html_bytes.decode("utf-8", errors="ignore")
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', text)
    if m:
        return m.group(1)
    m2 = re.search(r'meta name="csrf-token"\s+content="([^"]+)"', text)
    return m2.group(1) if m2 else ""


class UnitHelpersTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.app = create_app(TestingConfig)
        self.app.config["UPLOAD_FOLDER"] = self.tmp_dir

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_password_hashing_and_validation(self):
        hashed = hash_password("SecurePass1")
        self.assertNotEqual(hashed, "SecurePass1")
        self.assertTrue(verify_password(hashed, "SecurePass1"))
        self.assertFalse(verify_password(hashed, "WrongPass1"))
        self.assertFalse(is_strong_password("short1")[0])
        self.assertFalse(is_strong_password("alllettersonly")[0])
        self.assertFalse(is_strong_password("12345678")[0])
        self.assertTrue(is_strong_password("Strong123")[0])

    def test_email_and_redirect_validation(self):
        self.assertTrue(is_valid_email("student@college.edu"))
        self.assertFalse(is_valid_email("not-an-email"))
        self.assertEqual(safe_redirect_target("/dashboard"), "/dashboard")
        self.assertIsNone(safe_redirect_target("https://evil.com"))
        self.assertIsNone(safe_redirect_target("//evil.com"))

    def test_pdf_validation_accepts_genuine_and_rejects_bad_files(self):
        with self.app.app_context():
            # Valid PDF
            good = FileStorage(stream=io.BytesIO(VALID_PDF_BYTES), filename="lecture.pdf", content_type="application/pdf")
            ok, meta = validate_and_save_pdf(good)
            self.assertTrue(ok)
            self.assertTrue(meta["file_name"].endswith(".pdf"))
            self.assertTrue(os.path.isfile(resolve_upload_path(meta["file_name"])))

            # Wrong extension
            bad_ext = FileStorage(stream=io.BytesIO(VALID_PDF_BYTES), filename="script.exe", content_type="application/pdf")
            ok, msg = validate_and_save_pdf(bad_ext)
            self.assertFalse(ok)
            self.assertIn("PDF", msg)

            # Spoofed extension with non-PDF bytes
            fake_pdf = FileStorage(stream=io.BytesIO(b"hello world not a pdf"), filename="fake.pdf", content_type="application/pdf")
            ok, msg = validate_and_save_pdf(fake_pdf)
            self.assertFalse(ok)
            self.assertIn("valid PDF", msg)

            # Path traversal guard
            self.assertIsNone(resolve_upload_path("../secret.pdf"))
            self.assertEqual(format_file_size(1536), "1.5 KB")


class IntegrationFlowsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.fake_db = FakeDB()
        self.app = create_app(TestingConfig)
        self.app.config["UPLOAD_FOLDER"] = self.tmp_dir
        self.client = self.app.test_client()

        self.patches = [
            patch("notenest.query_one", self.fake_db.query_one),
            patch("notenest.db.query_one", self.fake_db.query_one),
            patch("notenest.routes.main.query_one", self.fake_db.query_one),
            patch("notenest.routes.main.query_all", self.fake_db.query_all),
            patch("notenest.routes.main.get_subjects_list", lambda: list(self.fake_db.subjects)),
            patch("notenest.routes.auth.query_one", self.fake_db.query_one),
            patch("notenest.routes.auth.execute", self.fake_db.execute),
            patch("notenest.routes.notes.query_one", self.fake_db.query_one),
            patch("notenest.routes.notes.query_all", self.fake_db.query_all),
            patch("notenest.routes.notes.execute", self.fake_db.execute),
            patch("notenest.routes.notes.get_subjects_list", lambda: list(self.fake_db.subjects)),
            patch("notenest.routes.admin.query_one", self.fake_db.query_one),
            patch("notenest.routes.admin.query_all", self.fake_db.query_all),
            patch("notenest.routes.admin.execute", self.fake_db.execute),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _login(self, email, password):
        page = self.client.get("/login")
        csrf = extract_csrf(page.data)
        return self.client.post(
            "/login",
            data={"csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )

    def test_public_pages_and_protected_redirects(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/browse").status_code, 200)
        self.assertEqual(self.client.get("/nonexistent-page").status_code, 404)

        # Protected routes redirect unauthenticated users to login
        for path in ("/dashboard", "/upload", "/my-uploads", "/favorites", "/admin/"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 302)
            self.assertIn("/login", res.headers["Location"])

    def test_csrf_protection_blocks_missing_token(self):
        res = self.client.post("/login", data={"email": "priya@notenest.edu", "password": "Student@123"})
        self.assertEqual(res.status_code, 400)

    def test_register_upload_preview_download_favorite_flow(self):
        # Register new student
        reg_page = self.client.get("/register")
        csrf = extract_csrf(reg_page.data)
        res = self.client.post(
            "/register",
            data={
                "csrf_token": csrf,
                "full_name": "Karan Mehta",
                "email": "karan@college.edu",
                "department": "Computer Science",
                "semester": "4",
                "password": "Password1",
                "confirm_password": "Password1",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Welcome to NoteNest", res.data)

        # Upload PDF note
        up_page = self.client.get("/upload")
        csrf = extract_csrf(up_page.data)
        res = self.client.post(
            "/upload",
            data={
                "csrf_token": csrf,
                "title": "Operating Systems Unit 1 Notes",
                "subject": "Operating Systems",
                "semester": "4",
                "description": "Complete process scheduling and thread synchronization PDF notes.",
                "pdf_file": (io.BytesIO(VALID_PDF_BYTES), "os_unit1.pdf", "application/pdf"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Operating Systems Unit 1 Notes", res.data)

        # Preview & Download PDF
        with self.client.get("/notes/1/preview") as pv:
            self.assertEqual(pv.status_code, 200)
        with self.client.get("/notes/1/download") as dl:
            self.assertEqual(dl.status_code, 200)
            self.assertEqual(dl.mimetype, "application/pdf")
            self.assertIn("attachment", dl.headers.get("Content-Disposition", ""))
        self.assertEqual(self.fake_db.notes[0]["download_count"], 1)

        # AJAX Favorite Toggle
        fav_res = self.client.post(
            "/notes/1/favorite",
            headers={"X-Requested-With": "XMLHttpRequest", "X-CSRF-Token": csrf, "Accept": "application/json"},
        )
        self.assertEqual(fav_res.status_code, 200)
        data = fav_res.get_json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["favorited"])
        self.assertEqual(data["favorite_count"], 1)

        # Check My Uploads & Favorites & Dashboard pages
        self.assertEqual(self.client.get("/my-uploads").status_code, 200)
        self.assertEqual(self.client.get("/favorites").status_code, 200)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

        # Student must be blocked from Admin panel (403)
        self.assertEqual(self.client.get("/admin/").status_code, 403)

    def test_admin_access_and_moderation(self):
        # Seed a note owned by student 2
        self.fake_db.notes.append(
            {
                "id": 1,
                "user_id": 2,
                "title": "Sample Flagged Note",
                "description": "Note awaiting admin moderation review.",
                "subject": "Operating Systems",
                "semester": 4,
                "file_name": "missing_ok.pdf",
                "original_filename": "flagged.pdf",
                "file_size": 100,
                "download_count": 0,
                "is_approved": 1,
                "created_at": datetime.now(),
                "updated_at": datetime.now(),
            }
        )

        # Log in as Admin
        res = self._login("admin@notenest.edu", "Admin@123")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/users").status_code, 200)
        self.assertEqual(self.client.get("/admin/notes").status_code, 200)

        # Toggle note approval (hide note)
        notes_page = self.client.get("/admin/notes")
        csrf = extract_csrf(notes_page.data)
        self.client.post("/admin/notes/1/toggle-approval", data={"csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(self.fake_db.notes[0]["is_approved"], 0)

        # Suspend student user
        self.client.post("/admin/users/2/toggle-status", data={"csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(self.fake_db.users[1]["is_active"], 0)

        # Permanently remove note
        self.client.post("/admin/notes/1/remove", data={"csrf_token": csrf}, follow_redirects=True)
        self.assertEqual(len(self.fake_db.notes), 0)


if __name__ == "__main__":
    unittest.main()
