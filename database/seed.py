"""Database seeder for NoteNest demonstration data.

Generates genuine downloadable PDF documents (no external PDF library required)
and inserts sample users, notes, favorites, download logs, and a sample report.

Usage:
    flask seed-db
    # or
    python database/seed.py
"""

import os
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from notenest.auth_utils import hash_password
from notenest.db import execute, query_one


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def create_sample_pdf(filepath: Path, title: str, subject: str, semester: int, author: str, lines: list[str]) -> int:
    """Write a valid single-page PDF 1.4 file with clean readable typography."""
    content_cmds = [
        "BT",
        "/F2 18 Tf",
        "50 770 Td",
        f"({_escape_pdf_text('NoteNest - Academic Study Notes')}) Tj",
        "0 -30 Td",
        "/F2 15 Tf",
        f"({_escape_pdf_text(title[:70])}) Tj",
        "0 -22 Td",
        "/F1 11 Tf",
        f"({_escape_pdf_text(f'Subject: {subject}  |  Semester: {semester}  |  Author: {author}')}) Tj",
        "0 -14 Td",
        f"({_escape_pdf_text('-' * 82)}) Tj",
        "0 -24 Td",
    ]
    for line in lines:
        content_cmds.append(f"({_escape_pdf_text(line[:88])}) Tj")
        content_cmds.append("0 -18 Td")
    content_cmds.append("0 -24 Td")
    content_cmds.append("/F1 9 Tf")
    content_cmds.append(f"({_escape_pdf_text('Sample study material generated for NoteNest demonstration.')}) Tj")
    content_cmds.append("ET")
    stream_bytes = "\n".join(content_cmds).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 820] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf_parts = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets = [0]
    for obj in objects:
        offsets.append(sum(len(p) for p in pdf_parts))
        pdf_parts.append(obj)

    xref_pos = sum(len(p) for p in pdf_parts)
    xref = [f"xref\n0 {len(objects) + 1}\n", "0000000000 65535 f \n"]
    for off in offsets[1:]:
        xref.append(f"{off:010d} 00000 n \n")
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    )
    pdf_parts.append("".join(xref).encode("ascii"))
    pdf_parts.append(trailer.encode("ascii"))

    data = b"".join(pdf_parts)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_bytes(data)
    return len(data)


SAMPLE_NOTES = [
    {
        "title": "DBMS Normalization, Keys & SQL Joins Complete Guide",
        "subject": "Database Management Systems",
        "semester": 3,
        "author_email": "aarav@notenest.edu",
        "filename": "DBMS_Normalization_SQL_Guide.pdf",
        "downloads": 42,
        "description": (
            "Comprehensive unit summary covering ER diagrams, functional dependencies, "
            "1NF through BCNF normalization with worked examples, ACID properties, and SQL join cheat sheets."
        ),
        "lines": [
            "1. Functional Dependencies & Armstrong's Axioms",
            "   - Reflexivity, Augmentation, Transitivity rules.",
            "2. Normal Forms (1NF, 2NF, 3NF, BCNF)",
            "   - Eliminate repeating groups, partial and transitive dependencies.",
            "3. SQL Joins Quick Reference",
            "   - INNER JOIN, LEFT OUTER JOIN, RIGHT OUTER JOIN, FULL JOIN.",
            "4. ACID Transaction Properties",
            "   - Atomicity, Consistency, Isolation, Durability with examples.",
        ],
    },
    {
        "title": "Data Structures & Algorithms – Trees, Graphs & DP",
        "subject": "Data Structures & Algorithms",
        "semester": 3,
        "author_email": "priya@notenest.edu",
        "filename": "DSA_Trees_Graphs_DP.pdf",
        "downloads": 67,
        "description": (
            "Exam-focused revision notes covering BSTs, AVL rotations, BFS/DFS traversals, "
            "Dijkstra's shortest path, MST algorithms, and dynamic programming patterns."
        ),
        "lines": [
            "1. Balanced Binary Search Trees",
            "   - AVL LL, RR, LR, RL rotations and O(log n) guarantees.",
            "2. Graph Traversal & Shortest Paths",
            "   - BFS (queue, unweighted shortest path), DFS (stack/recursion).",
            "   - Dijkstra's algorithm for non-negative edge weights.",
            "3. Dynamic Programming Patterns",
            "   - 0/1 Knapsack, Longest Common Subsequence, Coin Change.",
            "4. Time Complexity Summary Table included.",
        ],
    },
    {
        "title": "Operating Systems – CPU Scheduling & Deadlocks",
        "subject": "Operating Systems",
        "semester": 4,
        "author_email": "rohan@notenest.edu",
        "filename": "OS_Scheduling_Deadlocks.pdf",
        "downloads": 38,
        "description": (
            "Detailed notes explaining FCFS, SJF, Round Robin scheduling Gantt charts, "
            "semaphores, mutexes, Coffman deadlock conditions, and Banker's Algorithm."
        ),
        "lines": [
            "1. CPU Scheduling Algorithms",
            "   - FCFS, Shortest Job First (SJF), Priority, Round Robin.",
            "2. Process Synchronization",
            "   - Critical section problem, mutex locks, counting semaphores.",
            "3. Deadlock Characterization",
            "   - Mutual exclusion, Hold & wait, No preemption, Circular wait.",
            "4. Banker's Algorithm for Safe State Verification.",
        ],
    },
    {
        "title": "Computer Networks – OSI Model & TCP/IP Deep Dive",
        "subject": "Computer Networks",
        "semester": 5,
        "author_email": "aarav@notenest.edu",
        "filename": "CN_OSI_TCPIP_Notes.pdf",
        "downloads": 29,
        "description": (
            "Layered comparison of the 7-layer OSI model vs TCP/IP stack, IPv4 subnetting tricks, "
            "TCP three-way handshake, congestion control, and DNS/HTTP workflows."
        ),
        "lines": [
            "1. OSI 7-Layer Architecture vs TCP/IP 4-Layer Model",
            "2. IPv4 Subnetting & CIDR Notation",
            "   - Quick formulas for host count and subnet masks.",
            "3. TCP Three-Way Handshake (SYN, SYN-ACK, ACK)",
            "4. Congestion Control: Slow Start, AIMD, Fast Recovery.",
            "5. Application Protocols: HTTP/HTTPS, DNS, SMTP, FTP.",
        ],
    },
    {
        "title": "Full-Stack Web Development with Flask & Bootstrap 5",
        "subject": "Web Development",
        "semester": 5,
        "author_email": "priya@notenest.edu",
        "filename": "WebDev_Flask_Bootstrap5.pdf",
        "downloads": 51,
        "description": (
            "Practical workshop handbook covering semantic HTML5, responsive Bootstrap 5 grids, "
            "JavaScript Fetch API, Flask blueprints, Jinja2 templating, and session security."
        ),
        "lines": [
            "1. Modern HTML5 & Responsive Bootstrap 5 Grid System",
            "2. Flask Application Factory & Modular Blueprints",
            "3. Jinja2 Template Inheritance, Macros & Custom Filters",
            "4. Secure Authentication: Password Hashing & CSRF Tokens",
            "5. Connecting Flask to MySQL using Parameterized Queries.",
        ],
    },
    {
        "title": "Machine Learning Fundamentals – Regression to Neural Nets",
        "subject": "Machine Learning",
        "semester": 6,
        "author_email": "rohan@notenest.edu",
        "filename": "ML_Fundamentals_Notes.pdf",
        "downloads": 44,
        "description": (
            "Concise mathematical intuition for linear/logistic regression, gradient descent, "
            "decision trees, SVMs, overfitting vs underfitting, and evaluation metrics."
        ),
        "lines": [
            "1. Supervised vs Unsupervised Learning Overview",
            "2. Linear & Logistic Regression with Gradient Descent",
            "3. Bias-Variance Tradeoff & Regularization (L1 / L2)",
            "4. Classification Metrics: Precision, Recall, F1-Score, ROC-AUC",
            "5. Introduction to Multilayer Perceptrons & Backpropagation.",
        ],
    },
    {
        "title": "Engineering Mathematics – Linear Algebra & Probability",
        "subject": "Mathematics",
        "semester": 2,
        "author_email": "priya@notenest.edu",
        "filename": "Math_LinearAlgebra_Probability.pdf",
        "downloads": 33,
        "description": (
            "Solved lecture notes on matrices, eigenvalues/eigenvectors, vector spaces, "
            "Bayes' theorem, random variables, and standard probability distributions."
        ),
        "lines": [
            "1. Matrix Operations, Rank & Systems of Linear Equations",
            "2. Eigenvalues, Eigenvectors & Diagonalization",
            "3. Conditional Probability & Bayes' Theorem",
            "4. Discrete Distributions: Binomial, Poisson",
            "5. Continuous Distributions: Uniform, Exponential, Normal.",
        ],
    },
    {
        "title": "Software Engineering – SDLC, Agile & UML Diagrams",
        "subject": "Software Engineering",
        "semester": 4,
        "author_email": "aarav@notenest.edu",
        "filename": "SE_SDLC_Agile_UML.pdf",
        "downloads": 21,
        "description": (
            "Study notes comparing Waterfall, Spiral, and Agile Scrum models, requirement "
            "engineering, UML class/sequence diagrams, and black-box vs white-box testing."
        ),
        "lines": [
            "1. Software Development Life Cycle (SDLC) Models",
            "2. Agile Principles & Scrum Ceremonies",
            "3. Functional vs Non-Functional Requirements",
            "4. UML Diagrams: Use Case, Class, Sequence, Activity",
            "5. Testing Levels: Unit, Integration, System, Acceptance.",
        ],
    },
]


def run_seed(app):
    """Idempotently populate sample users, notes, PDFs, favorites, and logs."""
    with app.app_context():
        upload_dir = Path(app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)

        # 1. Seed sample users
        users_to_seed = [
            (
                "Admin Coordinator",
                app.config["ADMIN_EMAIL"].lower(),
                app.config["ADMIN_PASSWORD"],
                "admin",
                "Administration",
                8,
                "Platform administrator maintaining quality and safety on NoteNest.",
            ),
            (
                "Priya Sharma",
                "priya@notenest.edu",
                "Student@123",
                "student",
                "Computer Science",
                6,
                "Sharing clean DSA, Web Dev, and Math notes from class lectures.",
            ),
            (
                "Aarav Patel",
                "aarav@notenest.edu",
                "Student@123",
                "student",
                "Information Technology",
                5,
                "Passionate about databases, distributed systems, and backend engineering.",
            ),
            (
                "Rohan Verma",
                "rohan@notenest.edu",
                "Student@123",
                "student",
                "Data Science",
                6,
                "AI/ML enthusiast compiling concise revision sheets for semester exams.",
            ),
        ]

        user_ids: dict[str, int] = {}
        for full_name, email, pw, role, dept, sem, bio in users_to_seed:
            row = query_one("SELECT id FROM users WHERE email = %s", (email,))
            if row:
                user_ids[email] = row["id"]
            else:
                uid = execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, department, semester, bio)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (full_name, email, hash_password(pw), role, dept, sem, bio),
                )
                user_ids[email] = uid

        # 2. Seed sample notes & real PDF files
        note_ids: list[int] = []
        for item in SAMPLE_NOTES:
            existing = query_one(
                "SELECT id FROM notes WHERE title = %s AND original_filename = %s",
                (item["title"], item["filename"]),
            )
            if existing:
                note_ids.append(existing["id"])
                continue

            author_id = user_ids[item["author_email"]]
            author_name = item["author_email"].split("@")[0].title()
            stored_name = f"{uuid.uuid4().hex}.pdf"
            file_path = upload_dir / stored_name
            size_bytes = create_sample_pdf(
                file_path,
                title=item["title"],
                subject=item["subject"],
                semester=item["semester"],
                author=author_name,
                lines=item["lines"],
            )

            nid = execute(
                """
                INSERT INTO notes (
                    user_id, title, description, subject, semester,
                    file_name, original_filename, file_size, download_count, is_approved
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
                """,
                (
                    author_id,
                    item["title"],
                    item["description"],
                    item["subject"],
                    item["semester"],
                    stored_name,
                    item["filename"],
                    size_bytes,
                    item["downloads"],
                ),
            )
            note_ids.append(nid)

        # 3. Seed sample favorites
        priya_id = user_ids.get("priya@notenest.edu")
        aarav_id = user_ids.get("aarav@notenest.edu")
        rohan_id = user_ids.get("rohan@notenest.edu")

        if priya_id and len(note_ids) >= 4:
            for nid in (note_ids[0], note_ids[2], note_ids[5]):
                execute("INSERT IGNORE INTO favorites (user_id, note_id) VALUES (%s, %s)", (priya_id, nid))
        if aarav_id and len(note_ids) >= 5:
            for nid in (note_ids[1], note_ids[4]):
                execute("INSERT IGNORE INTO favorites (user_id, note_id) VALUES (%s, %s)", (aarav_id, nid))
        if rohan_id and len(note_ids) >= 2:
            execute("INSERT IGNORE INTO favorites (user_id, note_id) VALUES (%s, %s)", (rohan_id, note_ids[1]))

        # 4. Seed a few download logs for student dashboard history
        existing_logs = query_one("SELECT COUNT(*) AS cnt FROM download_logs")
        if existing_logs and existing_logs["cnt"] == 0 and priya_id and len(note_ids) >= 3:
            for nid in (note_ids[0], note_ids[2], note_ids[3]):
                execute(
                    "INSERT INTO download_logs (note_id, user_id) VALUES (%s, %s)",
                    (nid, priya_id),
                )

        # 5. Seed one sample pending report for Admin moderation demo
        existing_reports = query_one("SELECT COUNT(*) AS cnt FROM note_reports")
        if existing_reports and existing_reports["cnt"] == 0 and aarav_id and len(note_ids) >= 8:
            execute(
                "INSERT INTO note_reports (note_id, reporter_id, reason, status) VALUES (%s, %s, %s, 'pending')",
                (note_ids[7], aarav_id, "Demo flag: please verify unit 3 syllabus alignment."),
            )

        print(f"Seed complete: {len(user_ids)} users, {len(note_ids)} sample PDF notes ready.")


if __name__ == "__main__":
    from notenest import create_app
    flask_app = create_app()
    run_seed(flask_app)
