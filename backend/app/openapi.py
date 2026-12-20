"""OpenAPI / Swagger UI configuration served at `/docs`."""

from __future__ import annotations

from typing import Any

from flasgger import Swagger
from flask import Flask


def _build_paths_from_url_map(app: Flask) -> dict[str, Any]:
    """Build OpenAPI path entries directly from registered `/api/` Flask routes."""
    paths: dict[str, Any] = {}
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if not rule.rule.startswith("/api/"):
            continue
        # Convert Flask <param> to OpenAPI {param}
        openapi_path = rule.rule.replace("<", "{").replace(">", "}")
        view_fn = app.view_functions.get(rule.endpoint)
        summary = (view_fn.__doc__ or "").strip().splitlines()[0] if view_fn else rule.endpoint
        tag = rule.endpoint.split(".")[0].capitalize()
        methods_map = paths.setdefault(openapi_path, {})

        params = [
            {
                "name": arg,
                "in": "path",
                "required": True,
                "type": "string",
            }
            for arg in sorted(rule.arguments)
        ]

        for method in sorted((rule.methods or set()) - {"HEAD", "OPTIONS"}):
            op: dict[str, Any] = {
                "tags": [tag],
                "summary": summary,
                "responses": {
                    "200": {"description": "Success"},
                    "400": {"description": "Bad Request"},
                    "401": {"description": "Unauthorized"},
                    "403": {"description": "Forbidden"},
                },
            }
            if params:
                op["parameters"] = params
            if openapi_path not in {"/api/v1/health", "/api/v1/auth/login"}:
                op["security"] = [{"Bearer": []}]
            methods_map[method.lower()] = op
    return paths


def init_swagger(app: Flask) -> None:
    """Attach Swagger UI at `/docs` and OpenAPI spec at `/apispec.json`."""
    swagger_config = {
        "headers": [],
        "specs": [
            {
                "endpoint": "apispec",
                "route": "/apispec.json",
                "rule_filter": lambda _rule: False,
                "model_filter": lambda _tag: True,
            }
        ],
        "static_url_path": "/flasgger_static",
        "swagger_ui": True,
        "specs_route": "/docs",
    }
    template = {
        "swagger": "2.0",
        "info": {
            "title": "Blockchain Crime Evidence Management API",
            "description": (
                "REST API v1 for tamper-evident crime evidence registration, AES-256-GCM "
                "encrypted off-chain storage, Solidity chain-of-custody tracking, verification, "
                "and PDF/CSV reporting."
            ),
            "version": "1.0.0",
        },
        "basePath": "/",
        "securityDefinitions": {
            "Bearer": {
                "type": "apiKey",
                "name": "Authorization",
                "in": "header",
                "description": "JWT Authorization header: `Bearer <access_token>`",
            }
        },
        "paths": _build_paths_from_url_map(app),
    }
    Swagger(app, config=swagger_config, template=template)
