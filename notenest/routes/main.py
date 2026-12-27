"""Public routes: Home page, Browse/Search/Filter, and Note Detail."""

import math
from flask import Blueprint, abort, current_app, g, render_template, request
from notenest.db import get_subjects_list, query_all, query_one

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Home page with hero section, platform stats, features, and latest notes."""
    db_error = None
    stats = {"notes": 0, "students": 0, "downloads": 0, "subjects": 0}
    recent_notes = []
    popular_subjects = []

    try:
        stats_row = query_one(
            """
            SELECT
                (SELECT COUNT(*) FROM notes WHERE is_approved = 1) AS notes,
                (SELECT COUNT(*) FROM users WHERE role = 'student' AND is_active = 1) AS students,
                (SELECT COALESCE(SUM(download_count), 0) FROM notes WHERE is_approved = 1) AS downloads,
                (SELECT COUNT(DISTINCT subject) FROM notes WHERE is_approved = 1) AS subjects
            """
        )
        if stats_row:
            stats = {k: int(stats_row[k] or 0) for k in stats}

        user_id = g.user["id"] if g.get("user") else -1
        recent_notes = query_all(
            """
            SELECT n.id, n.title, n.description, n.subject, n.semester,
                   n.original_filename, n.file_size, n.download_count, n.created_at,
                   u.full_name AS author_name,
                   (SELECT COUNT(*) FROM favorites f WHERE f.note_id = n.id) AS favorite_count,
                   EXISTS(SELECT 1 FROM favorites f WHERE f.note_id = n.id AND f.user_id = %s) AS is_favorited
            FROM notes n
            JOIN users u ON u.id = n.user_id
            WHERE n.is_approved = 1
            ORDER BY n.created_at DESC
            LIMIT 6
            """,
            (user_id,),
        )

        popular_subjects = query_all(
            """
            SELECT subject, COUNT(*) AS note_count, COALESCE(SUM(download_count), 0) AS total_downloads
            FROM notes
            WHERE is_approved = 1
            GROUP BY subject
            ORDER BY note_count DESC, total_downloads DESC
            LIMIT 6
            """
        )
    except Exception as exc:
        db_error = str(exc)

    return render_template(
        "main/index.html",
        stats=stats,
        recent_notes=recent_notes,
        popular_subjects=popular_subjects,
        db_error=db_error,
    )


@main_bp.route("/browse")
def browse():
    """Browse, search, filter by subject/semester, sort, and paginate notes."""
    q = request.args.get("q", "").strip()
    subject = request.args.get("subject", "").strip()
    semester_raw = request.args.get("semester", "").strip()
    sort = request.args.get("sort", "newest").strip()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = current_app.config["NOTES_PER_PAGE"]

    where_clauses = ["n.is_approved = 1"]
    params: list = []

    if q:
        like_term = f"%{q}%"
        where_clauses.append(
            "(n.title LIKE %s OR n.description LIKE %s OR n.subject LIKE %s OR u.full_name LIKE %s)"
        )
        params.extend([like_term, like_term, like_term, like_term])

    if subject:
        where_clauses.append("n.subject = %s")
        params.append(subject)

    selected_semester = None
    if semester_raw.isdigit():
        sem_val = int(semester_raw)
        if 1 <= sem_val <= 8:
            selected_semester = sem_val
            where_clauses.append("n.semester = %s")
            params.append(sem_val)

    sort_map = {
        "newest": "n.created_at DESC",
        "oldest": "n.created_at ASC",
        "popular": "n.download_count DESC, n.created_at DESC",
        "title": "n.title ASC",
    }
    order_by = sort_map.get(sort, "n.created_at DESC")
    if sort not in sort_map:
        sort = "newest"

    where_sql = " AND ".join(where_clauses)

    count_row = query_one(
        f"SELECT COUNT(*) AS total FROM notes n JOIN users u ON u.id = n.user_id WHERE {where_sql}",
        tuple(params),
    )
    total_notes = int(count_row["total"]) if count_row else 0
    total_pages = max(1, math.ceil(total_notes / per_page))
    page = min(page, total_pages)
    offset = (page - 1) * per_page

    user_id = g.user["id"] if g.get("user") else -1
    notes = query_all(
        f"""
        SELECT n.id, n.title, n.description, n.subject, n.semester,
               n.original_filename, n.file_size, n.download_count, n.created_at,
               u.full_name AS author_name, u.department AS author_department,
               (SELECT COUNT(*) FROM favorites f WHERE f.note_id = n.id) AS favorite_count,
               EXISTS(SELECT 1 FROM favorites f WHERE f.note_id = n.id AND f.user_id = %s) AS is_favorited
        FROM notes n
        JOIN users u ON u.id = n.user_id
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT %s OFFSET %s
        """,
        tuple([user_id, *params, per_page, offset]),
    )

    subjects = get_subjects_list()

    return render_template(
        "main/browse.html",
        notes=notes,
        subjects=subjects,
        total_notes=total_notes,
        page=page,
        total_pages=total_pages,
        q=q,
        selected_subject=subject,
        selected_semester=selected_semester,
        sort=sort,
    )


@main_bp.route("/notes/<int:note_id>")
def note_detail(note_id: int):
    """Detailed note view with metadata, inline PDF preview, favorite, download, and related notes."""
    user = g.get("user")
    user_id = user["id"] if user else -1

    note = query_one(
        """
        SELECT n.*, u.full_name AS author_name, u.department AS author_department,
               u.semester AS author_semester, u.id AS author_id,
               (SELECT COUNT(*) FROM favorites f WHERE f.note_id = n.id) AS favorite_count,
               EXISTS(SELECT 1 FROM favorites f WHERE f.note_id = n.id AND f.user_id = %s) AS is_favorited
        FROM notes n
        JOIN users u ON u.id = n.user_id
        WHERE n.id = %s
        """,
        (user_id, note_id),
    )

    if not note:
        abort(404)

    # Non-approved notes are only visible to their owner or an admin
    if not note["is_approved"]:
        if not user or (user["id"] != note["user_id"] and user["role"] != "admin"):
            abort(404)

    related_notes = query_all(
        """
        SELECT n.id, n.title, n.subject, n.semester, n.download_count, n.file_size,
               u.full_name AS author_name
        FROM notes n
        JOIN users u ON u.id = n.user_id
        WHERE n.subject = %s AND n.id <> %s AND n.is_approved = 1
        ORDER BY n.download_count DESC, n.created_at DESC
        LIMIT 4
        """,
        (note["subject"], note_id),
    )

    already_reported = False
    if user:
        rep = query_one(
            "SELECT id FROM note_reports WHERE note_id = %s AND reporter_id = %s AND status = 'pending'",
            (note_id, user["id"]),
        )
        already_reported = rep is not None

    return render_template(
        "main/note_detail.html",
        note=note,
        related_notes=related_notes,
        already_reported=already_reported,
    )
