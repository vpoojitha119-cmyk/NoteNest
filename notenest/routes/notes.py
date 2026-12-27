
"""Authenticated student routes: Dashboard, Upload, Edit, Delete, Download, My Uploads, Favorites, Report."""

import os

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from notenest.auth_utils import login_required
from notenest.db import execute, get_subjects_list, query_all, query_one
from notenest.file_utils import (
    delete_upload_file,
    resolve_upload_path,
    validate_and_save_pdf,
    get_cloudinary_pdf_url,
    is_cloudinary_file,
)

notes_bp = Blueprint("notes", __name__)



@notes_bp.route("/dashboard")
@login_required
def dashboard():
    """Student dashboard with live database statistics, charts, and activity."""
    user_id = g.user["id"]

    stats_row = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM notes WHERE user_id = %s) AS my_uploads,
            (SELECT COALESCE(SUM(download_count), 0) FROM notes WHERE user_id = %s) AS my_downloads_received,
            (SELECT COUNT(*) FROM favorites WHERE user_id = %s) AS my_favorites,
            (SELECT COUNT(*) FROM download_logs WHERE user_id = %s) AS downloads_made,
            (SELECT COUNT(*) FROM notes WHERE is_approved = 1) AS total_platform_notes
        """,
        (user_id, user_id, user_id, user_id),
    ) or {}

    my_recent_notes = query_all(
        """
        SELECT id, title, subject, semester, file_size, download_count, is_approved, created_at
        FROM notes
        WHERE user_id = %s
        ORDER BY created_at DESC
        LIMIT 5
        """,
        (user_id,),
    )

    trending_notes = query_all(
        """
        SELECT n.id, n.title, n.subject, n.semester, n.download_count, n.file_size,
               u.full_name AS author_name,
               EXISTS(SELECT 1 FROM favorites f WHERE f.note_id = n.id AND f.user_id = %s) AS is_favorited
        FROM notes n
        JOIN users u ON u.id = n.user_id
        WHERE n.is_approved = 1
        ORDER BY n.download_count DESC, n.created_at DESC
        LIMIT 5
        """,
        (user_id,),
    )

    subject_breakdown = query_all(
        """
        SELECT subject, COUNT(*) AS note_count
        FROM notes
        WHERE is_approved = 1
        GROUP BY subject
        ORDER BY note_count DESC
        LIMIT 6
        """
    )

    recent_downloads = query_all(
        """
        SELECT n.id, n.title, n.subject, n.semester, dl.downloaded_at
        FROM download_logs dl
        JOIN notes n ON n.id = dl.note_id
        WHERE dl.user_id = %s AND n.is_approved = 1
        ORDER BY dl.downloaded_at DESC
        LIMIT 4
        """,
        (user_id,),
    )

    return render_template(
        "notes/dashboard.html",
        stats=stats_row,
        my_recent_notes=my_recent_notes,
        trending_notes=trending_notes,
        subject_breakdown=subject_breakdown,
        recent_downloads=recent_downloads,
    )


@notes_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    """Upload a new PDF academic note."""
    subjects = get_subjects_list()
    form_data = {
        "title": "",
        "description": "",
        "subject": subjects[0] if subjects else "Other",
        "custom_subject": "",
        "semester": g.user.get("semester") or 1,
    }

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        subject = request.form.get("subject", "").strip()
        custom_subject = request.form.get("custom_subject", "").strip()
        semester_raw = request.form.get("semester", "").strip()
        pdf_file = request.files.get("pdf_file")

        form_data = {
            "title": title,
            "description": description,
            "subject": subject,
            "custom_subject": custom_subject,
            "semester": int(semester_raw) if semester_raw.isdigit() else 1,
        }

        final_subject = custom_subject if subject == "__custom__" and custom_subject else subject

        errors = []
        if len(title) < 3 or len(title) > 180:
            errors.append("Title must be between 3 and 180 characters.")
        if len(description) < 10 or len(description) > 2000:
            errors.append("Description must be between 10 and 2,000 characters.")
        if not final_subject or len(final_subject) > 100:
            errors.append("Please select or enter a valid subject name.")
        if not semester_raw.isdigit() or not (1 <= int(semester_raw) <= 8):
            errors.append("Please select a valid semester (1–8).")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("notes/upload.html", subjects=subjects, form_data=form_data), 400

        ok, result = validate_and_save_pdf(pdf_file)
        if not ok:
            flash(str(result), "danger")
            return render_template("notes/upload.html", subjects=subjects, form_data=form_data), 400

        meta = result
        # Insert custom subject into reference subjects table if new
        if subject == "__custom__" and custom_subject:
            execute(
                "INSERT IGNORE INTO subjects (name, code, description) VALUES (%s, '', 'Student-added subject')",
                (final_subject,),
            )

        note_id = execute(
            """
            INSERT INTO notes (user_id, title, description, subject, semester, file_name, original_filename, file_size)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                g.user["id"],
                title,
                description,
                final_subject,
                int(semester_raw),
                meta["file_name"],
                meta["original_filename"],
                meta["file_size"],
            ),
        )

        flash("Your PDF note has been uploaded and published successfully!", "success")
        return redirect(url_for("main.note_detail", note_id=note_id))

    return render_template("notes/upload.html", subjects=subjects, form_data=form_data)


@notes_bp.route("/notes/<int:note_id>/edit", methods=["GET", "POST"])
@login_required
def edit_note(note_id: int):
    """Edit metadata or optionally replace the PDF for an existing note."""
    note = query_one("SELECT * FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    if note["user_id"] != g.user["id"] and g.user["role"] != "admin":
        abort(403, description="You can only edit notes that you uploaded.")

    subjects = get_subjects_list()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        subject = request.form.get("subject", "").strip()
        custom_subject = request.form.get("custom_subject", "").strip()
        semester_raw = request.form.get("semester", "").strip()
        pdf_file = request.files.get("pdf_file")

        final_subject = custom_subject if subject == "__custom__" and custom_subject else subject

        errors = []
        if len(title) < 3 or len(title) > 180:
            errors.append("Title must be between 3 and 180 characters.")
        if len(description) < 10 or len(description) > 2000:
            errors.append("Description must be between 10 and 2,000 characters.")
        if not final_subject or len(final_subject) > 100:
            errors.append("Please select or enter a valid subject name.")
        if not semester_raw.isdigit() or not (1 <= int(semester_raw) <= 8):
            errors.append("Please select a valid semester (1–8).")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("notes/edit.html", note=note, subjects=subjects), 400

        new_file_name = note["file_name"]
        new_original = note["original_filename"]
        new_size = note["file_size"]

        if pdf_file and pdf_file.filename:
            ok, result = validate_and_save_pdf(pdf_file)
            if not ok:
                flash(str(result), "danger")
                return render_template("notes/edit.html", note=note, subjects=subjects), 400
            old_file = note["file_name"]
            new_file_name = result["file_name"]
            new_original = result["original_filename"]
            new_size = result["file_size"]
            delete_upload_file(old_file)

        if subject == "__custom__" and custom_subject:
            execute(
                "INSERT IGNORE INTO subjects (name, code, description) VALUES (%s, '', 'Student-added subject')",
                (final_subject,),
            )

        execute(
            """
            UPDATE notes
            SET title = %s, description = %s, subject = %s, semester = %s,
                file_name = %s, original_filename = %s, file_size = %s
            WHERE id = %s
            """,
            (
                title,
                description,
                final_subject,
                int(semester_raw),
                new_file_name,
                new_original,
                new_size,
                note_id,
            ),
        )

        flash("Note updated successfully.", "success")
        return redirect(url_for("main.note_detail", note_id=note_id))

    return render_template("notes/edit.html", note=note, subjects=subjects)


@notes_bp.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id: int):
    """Delete a note and its PDF file from disk (owner or admin)."""
    note = query_one("SELECT id, user_id, file_name, title FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    if note["user_id"] != g.user["id"] and g.user["role"] != "admin":
        abort(403, description="You can only delete notes that you uploaded.")

    delete_upload_file(note["file_name"])
    execute("DELETE FROM notes WHERE id = %s", (note_id,))

    flash(f'"{note["title"]}" has been deleted permanently.', "info")
    next_target = request.form.get("next")
    if next_target == "admin":
        return redirect(url_for("admin.notes"))
    return redirect(url_for("notes.my_uploads"))



@notes_bp.route("/notes/<int:note_id>/download")
def download_note(note_id: int):
    """Download a note PDF and record analytics."""
    note = query_one("SELECT * FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    user = g.get("user")
    if not note["is_approved"]:
        if not user or (
            user["id"] != note["user_id"] and user["role"] != "admin"
        ):
            abort(404)

    stored_name = note["file_name"]

    if is_cloudinary_file(stored_name):
        pdf_url = get_cloudinary_pdf_url(stored_name, attachment=True)
        if not pdf_url:
            abort(404)
    else:
        file_path = resolve_upload_path(stored_name)
        if not file_path or not os.path.isfile(file_path):
            flash(
                "Sorry, the PDF file for this note could not be found.",
                "danger",
            )
            return redirect(url_for("main.note_detail", note_id=note_id))

    execute(
        "UPDATE notes SET download_count = download_count + 1 WHERE id = %s",
        (note_id,),
    )
    execute(
        "INSERT INTO download_logs (note_id, user_id) VALUES (%s, %s)",
        (note_id, user["id"] if user else None),
    )

    if is_cloudinary_file(stored_name):
        return redirect(pdf_url)

    return send_file(
        file_path,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=note["original_filename"] or f"notenest_{note_id}.pdf",
    )


@notes_bp.route("/notes/<int:note_id>/preview")
def preview_note(note_id: int):
    """Preview a note PDF inline."""
    note = query_one("SELECT * FROM notes WHERE id = %s", (note_id,))
    if not note:
        abort(404)

    user = g.get("user")
    if not note["is_approved"]:
        if not user or (
            user["id"] != note["user_id"] and user["role"] != "admin"
        ):
            abort(404)

    stored_name = note["file_name"]

    if is_cloudinary_file(stored_name):
        pdf_url = get_cloudinary_pdf_url(stored_name)
        if not pdf_url:
            abort(404)
        return redirect(pdf_url)

    file_path = resolve_upload_path(stored_name)
    if not file_path or not os.path.isfile(file_path):
        abort(404)

    return send_file(
        file_path,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=note["original_filename"] or f"notenest_{note_id}.pdf",
    )


@notes_bp.route("/my-uploads")
@login_required
def my_uploads():
    """Manage all notes uploaded by the logged-in student."""
    q = request.args.get("q", "").strip()
    user_id = g.user["id"]

    params: list = [user_id]
    where_sql = "n.user_id = %s"
    if q:
        where_sql += " AND (n.title LIKE %s OR n.subject LIKE %s)"
        like_term = f"%{q}%"
        params.extend([like_term, like_term])

    notes = query_all(
        f"""
        SELECT n.*,
               (SELECT COUNT(*) FROM favorites f WHERE f.note_id = n.id) AS favorite_count
        FROM notes n
        WHERE {where_sql}
        ORDER BY n.created_at DESC
        """,
        tuple(params),
    )

    totals = query_one(
        """
        SELECT COUNT(*) AS count,
               COALESCE(SUM(download_count), 0) AS downloads,
               COALESCE(SUM(file_size), 0) AS total_size
        FROM notes WHERE user_id = %s
        """,
        (user_id,),
    ) or {"count": 0, "downloads": 0, "total_size": 0}

    return render_template("notes/my_uploads.html", notes=notes, totals=totals, q=q)


@notes_bp.route("/favorites")
@login_required
def favorites():
    """Display all notes saved to the student's favorites."""
    user_id = g.user["id"]
    notes = query_all(
        """
        SELECT n.id, n.title, n.description, n.subject, n.semester,
               n.original_filename, n.file_size, n.download_count, n.created_at,
               u.full_name AS author_name,
               f.created_at AS favorited_at,
               (SELECT COUNT(*) FROM favorites f2 WHERE f2.note_id = n.id) AS favorite_count,
               1 AS is_favorited
        FROM favorites f
        JOIN notes n ON n.id = f.note_id
        JOIN users u ON u.id = n.user_id
        WHERE f.user_id = %s AND n.is_approved = 1
        ORDER BY f.created_at DESC
        """,
        (user_id,),
    )
    return render_template("notes/favorites.html", notes=notes)


@notes_bp.route("/notes/<int:note_id>/favorite", methods=["POST"])
@login_required
def toggle_favorite(note_id: int):
    """Toggle favorite status for a note. Supports AJAX JSON and standard form submit."""
    is_ajax = (
        request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or request.accept_mimetypes.best == "application/json"
    )

    note = query_one("SELECT id, title, is_approved FROM notes WHERE id = %s", (note_id,))
    if not note or not note["is_approved"]:
        if is_ajax:
            return jsonify({"ok": False, "error": "Note not found."}), 404
        abort(404)

    user_id = g.user["id"]
    existing = query_one(
        "SELECT id FROM favorites WHERE user_id = %s AND note_id = %s",
        (user_id, note_id),
    )

    if existing:
        execute("DELETE FROM favorites WHERE id = %s", (existing["id"],))
        favorited = False
        msg = "Removed from Favorites."
    else:
        execute(
            "INSERT IGNORE INTO favorites (user_id, note_id) VALUES (%s, %s)",
            (user_id, note_id),
        )
        favorited = True
        msg = "Saved to Favorites!"

    fav_count_row = query_one("SELECT COUNT(*) AS cnt FROM favorites WHERE note_id = %s", (note_id,))
    favorite_count = int(fav_count_row["cnt"]) if fav_count_row else 0

    if is_ajax:
        return jsonify(
            {
                "ok": True,
                "favorited": favorited,
                "favorite_count": favorite_count,
                "message": msg,
            }
        )

    flash(msg, "success" if favorited else "info")
    return redirect(request.referrer or url_for("main.note_detail", note_id=note_id))


@notes_bp.route("/notes/<int:note_id>/report", methods=["POST"])
@login_required
def report_note(note_id: int):
    """Submit an inappropriate content report for admin review."""
    note = query_one("SELECT id, user_id, title FROM notes WHERE id = %s AND is_approved = 1", (note_id,))
    if not note:
        abort(404)

    if note["user_id"] == g.user["id"]:
        flash("You cannot report your own note.", "warning")
        return redirect(url_for("main.note_detail", note_id=note_id))

    reason = request.form.get("reason", "").strip()
    if len(reason) < 5 or len(reason) > 400:
        flash("Please provide a brief reason (5–400 characters) for reporting this note.", "danger")
        return redirect(url_for("main.note_detail", note_id=note_id))

    existing = query_one(
        "SELECT id FROM note_reports WHERE note_id = %s AND reporter_id = %s AND status = 'pending'",
        (note_id, g.user["id"]),
    )
    if existing:
        flash("You already have a pending report for this note.", "info")
        return redirect(url_for("main.note_detail", note_id=note_id))

    execute(
        "INSERT INTO note_reports (note_id, reporter_id, reason) VALUES (%s, %s, %s)",
        (note_id, g.user["id"], reason),
    )
    flash("Thank you. This note has been flagged for administrator review.", "success")
    return redirect(url_for("main.note_detail", note_id=note_id))
