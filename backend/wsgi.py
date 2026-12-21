"""WSGI / CLI entry point for running the Flask backend."""

from __future__ import annotations

import os

from app import create_app
from app.seed_data import auto_seed_if_enabled

app = create_app()
auto_seed_if_enabled(app)

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    app.run(host=host, port=port)
