"""Consistent JSON error types and Flask error handlers."""

from __future__ import annotations

from typing import Any

from flask import Flask, jsonify
from flask_jwt_extended.exceptions import JWTExtendedException
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    """Structured application error serialized to JSON without stack traces."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_response(status_code: int, code: str, message: str, details: Any = None):
    """Build standard error JSON response."""
    payload: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        payload["error"]["details"] = details
    return jsonify(payload), status_code


def register_error_handlers(app: Flask) -> None:
    """Attach global error handlers to the Flask application."""

    @app.errorhandler(APIError)
    def handle_api_error(err: APIError):
        return error_response(err.status_code, err.code, err.message, err.details)

    @app.errorhandler(ValidationError)
    def handle_pydantic_error(err: ValidationError):
        return error_response(422, "VALIDATION_ERROR", "Invalid request payload.", err.errors())

    @app.errorhandler(JWTExtendedException)
    def handle_jwt_error(err: JWTExtendedException):
        return error_response(401, "AUTH_ERROR", str(err))

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        return error_response(
            err.code or 500,
            (err.name or "HTTP_ERROR").upper().replace(" ", "_"),
            err.description or "Request failed.",
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        app.logger.exception("Unhandled server exception: %s", type(err).__name__)
        return error_response(
            500,
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal error occurred.",
        )
