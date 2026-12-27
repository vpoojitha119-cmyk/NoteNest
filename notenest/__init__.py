"""Flask application factory for NoteNest."""

import os
import click
from datetime import datetime
from flask import Flask, g, render_template, session, request, abort, jsonify

from config import CONFIG_MAP, DevelopmentConfig
from notenest.db import close_db, get_db, init_schema, query_one
from notenest.auth_utils import get_csrf_token, validate_csrf
from notenest.file_utils import format_file_size


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="../static",
    )

    if isinstance(config_name, type):
        app.config.from_object(config_name)
    elif config_name and config_name in CONFIG_MAP:
        app.config.from_object(CONFIG_MAP[config_name])
    else:
        app.config.from_object(DevelopmentConfig)

    # Ensure upload folder exists
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Register teardown handler
    app.teardown_appcontext(close_db)

    # Load logged-in user and protect POST/PUT/DELETE requests with CSRF
    @app.before_request
    def load_logged_in_user():
        g.user = None
        user_id = session.get("user_id")
        if user_id is not None:
            try:
                user = query_one(
                    "SELECT id, full_name, email, role, department, semester, bio, is_active, created_at "
                    "FROM users WHERE id = %s",
                    (user_id,),
                )
            except Exception:
                user = None

            if user and user.get("is_active"):
                g.user = user
            elif user and not user.get("is_active"):
                session.clear()
                g.user = None

        # CSRF validation for state-changing requests
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and app.config.get("CSRF_ENABLED", True):
            if not validate_csrf():
                if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
                    return jsonify({"ok": False, "error": "Invalid or missing CSRF token."}), 400
                abort(400, description="Security check failed (invalid CSRF token). Please refresh and try again.")

    # Inject global template context
    @app.context_processor
    def inject_globals():
        return {
            "current_user": g.get("user"),
            "csrf_token": get_csrf_token,
            "current_year": datetime.now().year,
            "semesters_list": app.config["SEMESTERS"],
            "max_upload_mb": app.config["MAX_UPLOAD_MB"],
        }

    # Custom Jinja filters
    @app.template_filter("filesize")
    def filesize_filter(num_bytes):
        return format_file_size(num_bytes or 0)

    @app.template_filter("timeago")
    def timeago_filter(dt):
        if not dt:
            return ""
        now = datetime.now()
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        diff = now - dt
        seconds = int(diff.total_seconds())
        if seconds < 60:
            return "just now"
        minutes = seconds // 60
        if minutes < 60:
            return f"{minutes}m ago"
        hours = minutes // 60
        if hours < 24:
            return f"{hours}h ago"
        days = hours // 24
        if days < 30:
            return f"{days}d ago"
        months = days // 30
        if months < 12:
            return f"{months}mo ago"
        years = days // 365
        return f"{years}y ago"

    @app.template_filter("initials")
    def initials_filter(name):
        if not name:
            return "U"
        parts = [p for p in str(name).strip().split() if p]
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    # Register blueprints
    from notenest.routes.main import main_bp
    from notenest.routes.auth import auth_bp
    from notenest.routes.notes import notes_bp
    from notenest.routes.admin import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(notes_bp)
    app.register_blueprint(admin_bp)

    # Error handlers
    @app.errorhandler(400)
    def bad_request(error):
        return render_template("errors/403.html", code=400, title="Bad Request", message=error.description), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template(
            "errors/403.html",
            code=403,
            title="Access Denied",
            message=getattr(error, "description", "You do not have permission to access this page."),
        ), 403

    @app.errorhandler(404)
    def page_not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def file_too_large(error):
        max_mb = app.config["MAX_UPLOAD_MB"]
        return render_template(
            "errors/403.html",
            code=413,
            title="File Too Large",
            message=f"The uploaded file exceeds the maximum allowed size of {max_mb} MB.",
        ), 413

    @app.errorhandler(500)
    def server_error(error):
        return render_template("errors/500.html"), 500

    # CLI commands
    @app.cli.command("init-db")
    def init_db_command():
        """Create the MySQL database and tables from database/schema.sql."""
        init_schema(app)
        click.echo("Initialized NoteNest MySQL database successfully.")

    @app.cli.command("seed-db")
    def seed_db_command():
        """Populate sample accounts, PDF notes, favorites, and download logs."""
        from database.seed import run_seed
        run_seed(app)
        click.echo("Seeded NoteNest sample data successfully.")

    return app
