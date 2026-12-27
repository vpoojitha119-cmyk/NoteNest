"""Authentication, authorization, password hashing, and CSRF utilities."""

import hmac
import re
import secrets
from functools import wraps
from flask import abort, flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def hash_password(password: str) -> str:
    """Securely hash a plaintext password using Werkzeug's strong hash algorithm."""
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored hash."""
    if not password_hash or not password:
        return False
    return check_password_hash(password_hash, password)


def is_valid_email(email: str) -> bool:
    """Basic RFC-style email format validation."""
    return bool(email and len(email) <= 160 and EMAIL_REGEX.match(email))


def is_strong_password(password: str) -> tuple[bool, str]:
    """Validate password strength rules."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password):
        return False, "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number."
    return True, ""


def get_csrf_token() -> str:
    """Return the active session CSRF token, generating one if absent."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["csrf_token"] = token
    return token


def validate_csrf() -> bool:
    """Verify CSRF token submitted in form body or X-CSRF-Token header."""
    expected = session.get("csrf_token")
    if not expected:
        return False
    submitted = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    if not submitted:
        return False
    return hmac.compare_digest(str(expected), str(submitted))


def login_required(view):
    """Require an authenticated active user session."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    """Require an authenticated user with admin role."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = g.get("user")
        if user is None:
            flash("Please log in with an administrator account.", "warning")
            return redirect(url_for("auth.login", next=request.full_path))
        if user.get("role") != "admin":
            abort(403, description="Administrator privileges are required to view this page.")
        return view(*args, **kwargs)
    return wrapped_view


def safe_redirect_target(target: str | None) -> str | None:
    """Allow only relative internal redirects to prevent open-redirect attacks."""
    if not target:
        return None
    target = target.strip()
    if target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return None
