"""Entry point for NoteNest – Student Notes Sharing Platform."""

import os
from notenest import create_app

env_name = os.getenv("APP_ENV", "development").lower()
app = create_app(env_name)


if __name__ == "__main__":
    app.run(
        host=os.getenv("FLASK_HOST", "127.0.0.1"),
        port=int(os.getenv("FLASK_PORT", "5000")),
        debug=app.config.get("DEBUG", True),
    )
