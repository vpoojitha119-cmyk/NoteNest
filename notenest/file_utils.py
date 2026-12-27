"""Strict PDF upload validation and safe file storage utilities."""

import os
import uuid
from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}


def has_pdf_extension(filename: str) -> bool:
    """Check if the filename ends with .pdf."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_EXTENSIONS"]


def validate_and_save_pdf(file_storage) -> tuple[bool, dict | str]:
    """Validate an uploaded file is a genuine PDF and save it under a UUID name.

    Returns (True, metadata_dict) on success or (False, error_message) on failure.
    """
    if file_storage is None or not file_storage.filename:
        return False, "Please select a PDF file to upload."

    original_raw = file_storage.filename.strip()
    if not has_pdf_extension(original_raw):
        return False, "Only PDF files (.pdf) are allowed."

    original_safe = secure_filename(original_raw)
    if not original_safe or not original_safe.lower().endswith(".pdf"):
        original_safe = "document.pdf"

    mimetype = (file_storage.mimetype or "").lower().strip()
    if mimetype and mimetype not in ALLOWED_MIME_TYPES:
        return False, f"Invalid file type ({mimetype}). Please upload a valid PDF document."

    # Read magic bytes to ensure genuine PDF header
    stream = file_storage.stream
    stream.seek(0)
    header = stream.read(1024)
    if not header or b"%PDF-" not in header[:1024]:
        return False, "The uploaded file does not appear to be a valid PDF document."

    # Check non-empty size and max upload limit
    stream.seek(0, os.SEEK_END)
    file_size = stream.tell()
    stream.seek(0)

    if file_size <= 0:
        return False, "The uploaded PDF file is empty."

    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]
    if file_size > max_bytes:
        max_mb = current_app.config["MAX_UPLOAD_MB"]
        return False, f"File exceeds the maximum allowed size of {max_mb} MB."

    stored_name = f"{uuid.uuid4().hex}.pdf"
    upload_dir = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
    os.makedirs(upload_dir, exist_ok=True)
    target_path = os.path.realpath(os.path.join(upload_dir, stored_name))

    if not target_path.startswith(upload_dir + os.sep):
        return False, "Invalid upload path."

    file_storage.save(target_path)

    return True, {
        "file_name": stored_name,
        "original_filename": original_safe,
        "file_size": file_size,
    }


def resolve_upload_path(stored_name: str) -> str | None:
    """Safely resolve a stored upload filename to an absolute path inside UPLOAD_FOLDER."""
    if not stored_name or "/" in stored_name or "\\" in stored_name or ".." in stored_name:
        return None
    upload_dir = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
    target_path = os.path.realpath(os.path.join(upload_dir, stored_name))
    if not target_path.startswith(upload_dir + os.sep):
        return None
    return target_path


def delete_upload_file(stored_name: str) -> bool:
    """Remove a PDF file from disk if it safely exists."""
    path = resolve_upload_path(stored_name)
    if path and os.path.isfile(path):
        try:
            os.remove(path)
            return True
        except OSError:
            return False
    return False


def format_file_size(num_bytes: int) -> str:
    """Format byte size into a human-readable string."""
    size = float(max(0, int(num_bytes)))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{size:.1f} GB"
