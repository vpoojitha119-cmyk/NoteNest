"""Authentication routes: Register, Login, Logout, and Profile Management."""

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from notenest.auth_utils import (
    hash_password,
    is_strong_password,
    is_valid_email,
    login_required,
    safe_redirect_target,
    verify_password,
)
from notenest.db import execute, query_one

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Student registration page."""
    if g.get("user"):
        return redirect(url_for("notes.dashboard"))

    form_data = {
        "full_name": "",
        "email": "",
        "department": "Computer Science",
        "semester": 1,
    }

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        department = request.form.get("department", "Computer Science").strip()
        semester_raw = request.form.get("semester", "1").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {
            "full_name": full_name,
            "email": email,
            "department": department,
            "semester": int(semester_raw) if semester_raw.isdigit() else 1,
        }

        errors = []
        if len(full_name) < 2 or len(full_name) > 120:
            errors.append("Full name must be between 2 and 120 characters.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if not department or len(department) > 100:
            errors.append("Please provide your department or branch.")
        if not semester_raw.isdigit() or not (1 <= int(semester_raw) <= 8):
            errors.append("Please select a valid semester (1–8).")

        pw_ok, pw_msg = is_strong_password(password)
        if not pw_ok:
            errors.append(pw_msg)
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            existing = query_one("SELECT id FROM users WHERE email = %s", (email,))
            if existing:
                errors.append("An account with this email already exists. Please log in instead.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("auth/register.html", form_data=form_data), 400

        password_hash = hash_password(password)
        user_id = execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, department, semester)
            VALUES (%s, %s, %s, 'student', %s, %s)
            """,
            (full_name, email, password_hash, department, int(semester_raw)),
        )

        # Regenerate session state safely on registration
        session.clear()
        session.permanent = True
        session["user_id"] = user_id
        session["role"] = "student"

        flash(f"Welcome to NoteNest, {full_name}! Your account has been created.", "success")
        return redirect(url_for("notes.dashboard"))

    return render_template("auth/register.html", form_data=form_data)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Student & admin login page."""
    if g.get("user"):
        return redirect(url_for("admin.dashboard" if g.user["role"] == "admin" else "notes.dashboard"))

    next_url = safe_redirect_target(request.args.get("next") or request.form.get("next"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("auth/login.html", email=email, next_url=next_url), 400

        user = query_one(
            "SELECT id, full_name, email, password_hash, role, is_active FROM users WHERE email = %s",
            (email,),
        )

        if not user or not verify_password(user["password_hash"], password):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email, next_url=next_url), 401

        if not user["is_active"]:
            flash("Your account has been suspended. Please contact an administrator.", "danger")
            return render_template("auth/login.html", email=email, next_url=next_url), 403

        session.clear()
        session.permanent = remember
        session["user_id"] = user["id"]
        session["role"] = user["role"]

        flash(f"Welcome back, {user['full_name']}!", "success")
        if next_url:
            return redirect(next_url)
        return redirect(url_for("admin.dashboard" if user["role"] == "admin" else "notes.dashboard"))

    return render_template("auth/login.html", email="", next_url=next_url)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Clear the user session and log out."""
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """View and update user profile or change password."""
    user = g.user

    if request.method == "POST":
        action = request.form.get("action", "update_profile")

        if action == "update_profile":
            full_name = request.form.get("full_name", "").strip()
            department = request.form.get("department", "").strip()
            semester_raw = request.form.get("semester", "1").strip()
            bio = request.form.get("bio", "").strip()

            if len(full_name) < 2 or len(full_name) > 120:
                flash("Full name must be between 2 and 120 characters.", "danger")
            elif not department or len(department) > 100:
                flash("Department must be between 1 and 100 characters.", "danger")
            elif not semester_raw.isdigit() or not (1 <= int(semester_raw) <= 8):
                flash("Please choose a valid semester (1–8).", "danger")
            elif len(bio) > 300:
                flash("Bio must be 300 characters or fewer.", "danger")
            else:
                execute(
                    """
                    UPDATE users
                    SET full_name = %s, department = %s, semester = %s, bio = %s
                    WHERE id = %s
                    """,
                    (full_name, department, int(semester_raw), bio, user["id"]),
                )
                flash("Profile updated successfully.", "success")
                return redirect(url_for("auth.profile"))

        elif action == "change_password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            stored = query_one("SELECT password_hash FROM users WHERE id = %s", (user["id"],))
            if not stored or not verify_password(stored["password_hash"], current_pw):
                flash("Your current password is incorrect.", "danger")
            else:
                pw_ok, pw_msg = is_strong_password(new_pw)
                if not pw_ok:
                    flash(pw_msg, "danger")
                elif new_pw != confirm_pw:
                    flash("New password and confirmation do not match.", "danger")
                else:
                    execute(
                        "UPDATE users SET password_hash = %s WHERE id = %s",
                        (hash_password(new_pw), user["id"]),
                    )
                    flash("Password changed successfully.", "success")
                    return redirect(url_for("auth.profile"))

    stats = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM notes WHERE user_id = %s) AS uploaded_count,
            (SELECT COALESCE(SUM(download_count), 0) FROM notes WHERE user_id = %s) AS total_downloads,
            (SELECT COUNT(*) FROM favorites WHERE user_id = %s) AS favorites_count
        """,
        (user["id"], user["id"], user["id"]),
    ) or {"uploaded_count": 0, "total_downloads": 0, "favorites_count": 0}

    return render_template("auth/profile.html", stats=stats)
