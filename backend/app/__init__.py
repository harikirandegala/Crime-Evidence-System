"""Flask application factory for the Crime Evidence Management System."""

from __future__ import annotations

import os
import re
from typing import Any

from flask import Flask, g, jsonify
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

from app.blockchain.client import BlockchainClient
from app.blueprints.audit import audit_bp
from app.blueprints.auth import auth_bp
from app.blueprints.demo import demo_bp
from app.blueprints.evidence import evidence_bp
from app.blueprints.health import health_bp
from app.blueprints.reports import reports_bp
from app.blueprints.users import users_bp
from app.config import CONFIG_MAP
from app.errors import register_error_handlers
from app.extensions import Base, init_db_engine, jwt, limiter
from app.openapi import init_swagger
from app.storage import build_storage_provider

__version__ = "0.4.0"


def create_app(config_name: str | None = None, overrides: dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)  # type: ignore[method-assign]
    env = (config_name or os.getenv("FLASK_ENV", "development")).lower()
    cfg_cls = CONFIG_MAP.get(env, CONFIG_MAP["development"])
    app.config.from_object(cfg_cls)
    if overrides:
        app.config.update(overrides)

    # Database engine & session factory
    engine, session_factory = init_db_engine(app.config["DATABASE_URL"])
    app.extensions["db_engine"] = engine
    app.extensions["db_session_factory"] = session_factory
    app.extensions["storage_provider"] = build_storage_provider(app)
    app.extensions["blockchain_client"] = BlockchainClient.from_app(app)
    app.extensions["revoked_access_jtis"] = set()

    if env == "testing":
        Base.metadata.create_all(bind=engine)

    # Extensions
    cors_origins: list[str | re.Pattern[str]] = list(app.config["CORS_ORIGINS"])
    if os.getenv("RENDER") == "true":
        cors_origins.append(re.compile(r"^https://crime-evidence-ui(-[a-z0-9]+)?\.onrender\.com$"))
    CORS(
        app,
        resources={r"/api/*": {"origins": cors_origins}},
        supports_credentials=False,
    )
    jwt.init_app(app)
    limiter.init_app(app)

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(_jwt_header: dict[str, Any], jwt_payload: dict[str, Any]) -> bool:
        return jwt_payload.get("jti") in app.extensions["revoked_access_jtis"]

    @jwt.revoked_token_loader
    def revoked_token_callback(_jwt_header: dict[str, Any], _jwt_payload: dict[str, Any]):
        return (
            jsonify({"error": {"code": "TOKEN_REVOKED", "message": "Token has been revoked."}}),
            401,
        )

    @app.before_request
    def open_db_session() -> None:
        g.db_session = session_factory()

    @app.teardown_request
    def close_db_session(exc: BaseException | None) -> None:
        session = g.pop("db_session", None)
        if session is not None:
            if exc is not None:
                session.rollback()
            session.close()

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    register_error_handlers(app)

    # Register blueprints
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(evidence_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(demo_bp)

    init_swagger(app)

    @app.get("/")
    def index():
        """Root API discovery endpoint."""
        return (
            jsonify(
                {
                    "service": "Blockchain Crime Evidence Management API",
                    "version": __version__,
                    "health": "/api/v1/health",
                    "docs": "/docs",
                    "api_base": "/api/v1",
                }
            ),
            200,
        )

    return app
