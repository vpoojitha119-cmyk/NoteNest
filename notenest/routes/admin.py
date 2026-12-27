"""Admin dashboard routes: Manage users, moderate notes, and resolve reports."""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from notenest.auth_utils import admin_required
from notenest.db import execute, query_all, query_one
from notenest.file_utils import delete_upload_file

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/")
@admin_required
def dashboard():
    """Admin overview dashboard with platform analytics and pending moderation items."""
    stats = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM users) AS total_users,
            (SELECT COUNT(*) FROM users WHERE role = 'student' AND is_active = 1) AS active_students,
            (SELECT COUNT(*) FROM users WHERE is_active = 0) AS suspended_users,
            (SELECT COUNT(*) FROM notes) AS total_notes,
            (SELECT COUNT(*) FROM notes WHERE is_approved = 0) AS hidden_notes,
            (SELECT COALESCE(SUM(download_count), 0) FROM notes) AS total_downloads,
            (SELECT COUNT(*) FROM note_reports WHERE status = 'pending') AS pending_reports
        """
    ) or {}

    pending_reports = query_all(
        """
        SELECT r.id, r.reason, r.created_at,
               n.id AS note_id, n.title AS note_title, n.subject AS note_subject,
               u.full_name AS reporter_name,
               author.full_name AS author_name
        FROM note_reports r
        JOIN notes n ON n.id = r.note_id
        JOIN users u ON u.id = r.reporter_id
        JOIN users author ON author.id = n.user_id
        WHERE r.status = 'pending'
        ORDER BY r.created_at DESC
        LIMIT 8
        """
    )

    recent_users = query_all(
        """
        SELECT u.id, u.full_name, u.email, u.role, u.department, u.is_active, u.created_at,
               (SELECT COUNT(*) FROM notes n WHERE n.user_id = u.id) AS notes_count
        FROM users u
        ORDER BY u.created_at DESC
        LIMIT 6
        """
    )

    recent_notes = query_all(
        """
        SELECT n.id, n.title, n.subject, n.semester, n.download_count, n.is_approved, n.created_at,
               u.full_name AS author_name
        FROM notes n
        JOIN users u ON u.id = n.user_id
        ORDER BY n.created_at DESC
        LIMIT 6
        """
    )

    subject_stats = query_all(
        """
        SELECT subject, COUNT(*) AS note_count, COALESCE(SUM(download_count), 0) AS downloads
        FROM notes
        GROUP BY subject
        ORDER BY note_count DESC
        LIMIT 6
        """
    )

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        pending_reports=pending_reports,
        recent_users=recent_users,
        recent_notes=recent_notes,
        subject_stats=subject_stats,
    )


@admin_bp.route("/users")
@admin_required
def users():
    """Manage all registered users (search, filter, suspend/activate, role, delete)."""
    q = request.args.get("q", "").strip()
    role_filter = request.args.get("role", "").strip()
    status_filter = request.args.get("status", "").strip()

    where_clauses = ["1=1"]
    params: list = []

    if q:
        like_term = f"%{q}%"
        where_clauses.append("(u.full_name LIKE %s OR u.email LIKE %s OR u.department LIKE %s)")
        params.extend([like_term, like_term, like_term])
    if role_filter in ("student", "admin"):
        where_clauses.append("u.role = %s")
        params.append(role_filter)
    if status_filter == "active":
        where_clauses.append("u.is_active = 1")
    elif status_filter == "suspended":
        where_clauses.append("u.is_active = 0")

    where_sql = " AND ".join(where_clauses)
    users_list = query_all(
        f"""
        SELECT u.id, u.full_name, u.email, u.role, u.department, u.semester,
               u.is_active, u.created_at,
               (SELECT COUNT(*) FROM notes n WHERE n.user_id = u.id) AS notes_count,
               (SELECT COALESCE(SUM(n.download_count), 0) FROM notes n WHERE n.user_id = u.id) AS total_downloads
        FROM users u
        WHERE {where_sql}
        ORDER BY u.created_at DESC
        """,
        tuple(params),
    )

    return render_template(
        "admin/users.html",
        users=users_list,
        q=q,
        role_filter=role_filter,
        status_filter=status_filter,
    )


@admin_bp.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def toggle_user_status(user_id: int):
    """Activate or suspend a user account."""
    if user_id == g.user["id"]:
        flash("You cannot suspend your own administrator account.", "warning")
        return redirect(url_for("admin.users"))

    user = query_one("SELECT id, full_name, is_active FROM users WHERE id = %s", (user_id,))
    if not user:
        abort(404)

    new_status = 0 if user["is_active"] else 1
    execute("UPDATE users SET is_active = %s WHERE id = %s", (new_status, user_id))
    action_label = "activated" if new_status else "suspended"
    flash(f'Account for "{user["full_name"]}" has been {action_label}.', "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/toggle-role", methods=["POST"])
@admin_required
def toggle_user_role(user_id: int):
    """Promote a student to admin or demote an admin to student."""
    if user_id == g.user["id"]:
        flash("You cannot change your own role.", "warning")
        return redirect(url_for("admin.users"))

    user = query_one("SELECT id, full_name, role FROM users WHERE id = %s", (user_id,))
    if not user:
        abort(404)

    new_role = "student" if user["role"] == "admin" else "admin"
    execute("UPDATE users SET role = %s WHERE id = %s", (new_role, user_id))
    flash(f'"{user["full_name"]}" is now a {new_role}.', "success")
    return redirect(request.referrer or url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id: int):
    """Delete a user account and clean up all their uploaded PDF files."""
    if user_id == g.user["id"]:
        flash("You cannot delete your own administrator account.", "warning")
        return redirect(url_for("admin.users"))

    user = query_one("SELECT id, full_name FROM users WHERE id = %s", (user_id,))
    if not user:
        abort(404)

    user_files = query_all("SELECT file_name FROM notes WHERE user_id = %s", (user_id,))
    for row in user_files:
        delete_upload_file(row["file_name"])

    execute("DELETE FROM users WHERE id = %s", (user_id,))
    flash(f'User "{user["full_name"]}" and their uploaded notes were removed.', "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/notes")
@admin_required
def notes():
    """Content moderation console: review, hide/approve, delete notes, and handle reports."""
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    where_clauses = ["1=1"]
    params: list = []

    if q:
        like_term = f"%{q}%"
        where_clauses.append("(n.title LIKE %s OR n.subject LIKE %s OR u.full_name LIKE %s)")
        params.extend([like_term, like_term, like_term])

    if status_filter == "approved":
        where_clauses.append("n.is_approved = 1")
    elif status_filter == "hidden":
        where_clauses.append("n.is_approved = 0")
    elif status_filter == "reported":
        where_clauses.append(
            "EXISTS(SELECT 1 FROM note_reports r WHERE r.note_id = n.id AND r.status = 'pending')"
        )

    where_sql = " AND ".join(where_clauses)
    notes_list = query_all(
        f"""
        SELECT n.*, u.full_name AS author_name, u.email AS author_email,
               (SELECT COUNT(*) FROM note_reports r WHERE r.note_id = n.id AND r.status = 'pending') AS pending_reports_count,
               (SELECT COUNT(*) FROM favorites f WHERE f.note_id = n.id) AS favorite_count
        FROM notes n
        JOIN users u ON u.id = n.user_id
        WHERE {where_sql}
        ORDER BY pending_reports_count DESC, n.created_at DESC
        """,
        tuple(params),
    )

    reports = query_all(
        """
        SELECT r.id, r.note_id, r.reason, r.status, r.created_at,
               n.title AS note_title, n.subject AS note_subject,
               u.full_name AS reporter_name
        FROM note_reports r
        JOIN notes n ON n.id = r.note_id
        JOIN users u ON u.id = r.reporter_id
        ORDER BY (r.status = 'pending') DESC, r.created_at DESC
        LIMIT 25
        """
    )

    return render_template(
        "admin/notes.html",
        notes=notes_list,
        reports=reports,
        q=q,
        status_filter=status_filter,
    )


@admin_bp.route("/notes/<int:note_id>/toggle-approval", methods=["POST"])
@admin_required
def toggle_note_approval(note_id: int):
    """Hide or restore a note from public listings."""
    note = query_one("SELECT id, title, is_approved FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    new_state = 0 if note["is_approved"] else 1
    execute("UPDATE notes SET is_approved = %s WHERE id = %s", (new_state, note_id))
    label = "restored and published" if new_state else "hidden from public view"
    flash(f'Note "{note["title"]}" has been {label}.', "success")
    return redirect(request.referrer or url_for("admin.notes"))


@admin_bp.route("/notes/<int:note_id>/remove", methods=["POST"])
@admin_required
def remove_note(note_id: int):
    """Permanently delete inappropriate note content and its PDF file."""
    note = query_one("SELECT id, title, file_name FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    delete_upload_file(note["file_name"])
    execute("DELETE FROM notes WHERE id = %s", (note_id,))
    flash(f'Inappropriate note "{note["title"]}" has been permanently removed.', "info")
    return redirect(request.referrer or url_for("admin.notes"))


@admin_bp.route("/reports/<int:report_id>/resolve", methods=["POST"])
@admin_required
def resolve_report(report_id: int):
    """Mark a content report as resolved or dismissed."""
    action = request.form.get("action", "dismissed")
    if action not in ("resolved", "dismissed"):
        action = "dismissed"

    report = query_one("SELECT id, note_id FROM note_reports WHERE id = %s", (report_id,))
    if not report:
        abort(404)

    execute(
        "UPDATE note_reports SET status = %s, resolved_at = NOW() WHERE id = %s",
        (action, report_id),
    )
    if action == "resolved":
        execute("UPDATE notes SET is_approved = 0 WHERE id = %s", (report["note_id"],))
        flash("Report marked resolved and the associated note was hidden.", "success")
    else:
        flash("Report dismissed.", "info")

    return redirect(request.referrer or url_for("admin.notes"))
