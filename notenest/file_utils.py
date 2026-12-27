
"""PDF validation and Cloudinary/local file storage utilities."""

import os
import uuid

import cloudinary
import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}

CLOUDINARY_PREFIX = "cloudinary:"


def _configure_cloudinary():
    """Configure Cloudinary using private application settings."""
    cloud_name = current_app.config.get("CLOUDINARY_CLOUD_NAME")
    api_key = current_app.config.get("CLOUDINARY_API_KEY")
    api_secret = current_app.config.get("CLOUDINARY_API_SECRET")

    if not all((cloud_name, api_key, api_secret)):
        raise RuntimeError("Cloudinary credentials are not configured.")

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def has_pdf_extension(filename: str) -> bool:
    """Check whether the filename ends with .pdf."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in current_app.config["ALLOWED_EXTENSIONS"]
    )


def validate_and_save_pdf(file_storage) -> tuple[bool, dict | str]:
    """Validate a PDF and upload it to Cloudinary."""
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
        return False, (
            f"Invalid file type ({mimetype}). "
            "Please upload a valid PDF document."
        )

    stream = file_storage.stream
    stream.seek(0)
    header = stream.read(1024)

    if not header or b"%PDF-" not in header[:1024]:
        return False, "The uploaded file does not appear to be a valid PDF document."

    stream.seek(0, os.SEEK_END)
    file_size = stream.tell()
    stream.seek(0)

    if file_size <= 0:
        return False, "The uploaded PDF file is empty."

    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]
    if file_size > max_bytes:
        max_mb = current_app.config["MAX_UPLOAD_MB"]
        return False, f"File exceeds the maximum allowed size of {max_mb} MB."

    try:
        _configure_cloudinary()

        public_id = f"notenest/{uuid.uuid4().hex}"
        stream.seek(0)

        result = cloudinary.uploader.upload(
            file_storage,
            public_id=public_id,
            resource_type="image",
            overwrite=False,
            use_filename=False,
            unique_filename=False,
        )

        return True, {
            "file_name": CLOUDINARY_PREFIX + result["public_id"],
            "original_filename": original_safe,
            "file_size": file_size,
        }

    except Exception:
        current_app.logger.exception("Cloudinary PDF upload failed.")
        return False, "PDF upload failed. Please try again."


def is_cloudinary_file(stored_name: str) -> bool:
    """Check whether a stored file identifier belongs to Cloudinary."""
    return bool(stored_name and stored_name.startswith(CLOUDINARY_PREFIX))


def get_cloudinary_pdf_url(stored_name: str, attachment: bool = False) -> str | None:
    """Build a secure Cloudinary PDF delivery URL."""
    if not is_cloudinary_file(stored_name):
        return None

    public_id = stored_name[len(CLOUDINARY_PREFIX):]

    if not public_id or ".." in public_id or "\\" in public_id:
        return None

    try:
        _configure_cloudinary()

        flags = "attachment" if attachment else None

        url, _ = cloudinary_url(
            public_id,
            resource_type="image",
            format="pdf",
            secure=True,
            flags=flags,
        )
        return url

    except Exception:
        current_app.logger.exception("Could not build Cloudinary PDF URL.")
        return None


def resolve_upload_path(stored_name: str) -> str | None:
    """Safely resolve a legacy local upload filename."""
    if (
        not stored_name
        or is_cloudinary_file(stored_name)
        or "/" in stored_name
        or "\\" in stored_name
        or ".." in stored_name
    ):
        return None

    upload_dir = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
    target_path = os.path.realpath(os.path.join(upload_dir, stored_name))

    if not target_path.startswith(upload_dir + os.sep):
        return None

    return target_path


def delete_upload_file(stored_name: str) -> bool:
    """Delete a Cloudinary PDF or a legacy local PDF."""
    if is_cloudinary_file(stored_name):
        public_id = stored_name[len(CLOUDINARY_PREFIX):]

        try:
            _configure_cloudinary()
            result = cloudinary.uploader.destroy(
                public_id,
                resource_type="image",
                invalidate=True,
            )
            return result.get("result") == "ok"

        except Exception:
            current_app.logger.exception("Cloudinary PDF deletion failed.")
            return False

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
