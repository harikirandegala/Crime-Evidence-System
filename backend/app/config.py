"""Application configuration classes loaded from environment variables."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def _resolve_db_url(raw_url: str | None) -> str:
    if not raw_url:
        return f"sqlite:///{(ROOT_DIR / 'evidence_dev.db').as_posix()}"
    if raw_url.startswith("sqlite:///./"):
        rel = raw_url.removeprefix("sqlite:///./")
        return f"sqlite:///{(ROOT_DIR / rel).as_posix()}"
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgres://")
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgresql://")
    return raw_url


def _resolve_cors_origins() -> list[str]:
    origins = _parse_csv(
        os.getenv("CORS_ORIGINS"),
        ["http://localhost:5173", "http://127.0.0.1:5173"],
    )
    frontend_host = (os.getenv("FRONTEND_HOST") or "").strip()
    if frontend_host:
        https_origin = f"https://{frontend_host}"
        if https_origin not in origins:
            origins.append(https_origin)
    return origins


def _resolve_chain_rpc_url() -> str:
    explicit = (os.getenv("CHAIN_RPC_URL") or "").strip()
    if explicit:
        return explicit
    chain_origin = (os.getenv("CHAIN_RPC_ORIGIN") or "").strip()
    if chain_origin:
        return chain_origin.rstrip("/")
    chain_hostport = (os.getenv("CHAIN_RPC_HOSTPORT") or "").strip()
    if chain_hostport:
        return f"http://{chain_hostport}"
    chain_host = (os.getenv("CHAIN_RPC_HOST") or "").strip()
    if chain_host:
        return f"https://{chain_host}"
    return "http://127.0.0.1:8545"


def _resolve_storage_path(raw_path: str | None) -> str:
    if not raw_path:
        return str((ROOT_DIR / "storage").resolve())
    p = Path(raw_path)
    if not p.is_absolute():
        return str((ROOT_DIR / p).resolve())
    return str(p)


class BaseConfig:
    """Base configuration shared across environments."""

    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-insecure-secret-key-change-me-32bytes")
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "dev-insecure-jwt-key-change-me-32bytes")
    JWT_ACCESS_TOKEN_EXPIRES: timedelta = timedelta(
        seconds=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_SECONDS", "900"))
    )
    JWT_REFRESH_TOKEN_EXPIRES: timedelta = timedelta(
        seconds=int(os.getenv("JWT_REFRESH_TOKEN_EXPIRES_SECONDS", "604800"))
    )
    JWT_TOKEN_LOCATION = ["headers"]

    DEMO_MODE: bool = _parse_bool(os.getenv("DEMO_MODE"), default=True)
    AUTO_SEED: bool = _parse_bool(os.getenv("AUTO_SEED"), default=False)
    CORS_ORIGINS: list[str] = _resolve_cors_origins()
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "100"))
    MAX_CONTENT_LENGTH: int = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_EXTENSIONS: set[str] = set(
        ext.lower().lstrip(".")
        for ext in _parse_csv(
            os.getenv("ALLOWED_EXTENSIONS"),
            [
                "mp4",
                "avi",
                "mov",
                "mkv",
                "jpg",
                "jpeg",
                "png",
                "webp",
                "wav",
                "mp3",
                "pdf",
                "txt",
                "json",
                "csv",
            ],
        )
    )

    RATELIMIT_STORAGE_URI: str = os.getenv("RATE_LIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED: bool = True

    MAX_FAILED_LOGINS: int = int(os.getenv("MAX_FAILED_LOGINS", "5"))
    LOCKOUT_MINUTES: int = int(os.getenv("LOCKOUT_MINUTES", "15"))

    DATABASE_URL: str = _resolve_db_url(os.getenv("DATABASE_URL"))

    AES_MASTER_KEY: str = os.getenv("AES_MASTER_KEY", "0" * 64)
    STORAGE_PROVIDER: str = os.getenv("STORAGE_PROVIDER", "local").lower()
    LOCAL_STORAGE_PATH: str = _resolve_storage_path(os.getenv("LOCAL_STORAGE_PATH"))
    IPFS_API_URL: str = os.getenv("IPFS_API_URL", "http://127.0.0.1:5001")

    CHAIN_RPC_URL: str = _resolve_chain_rpc_url()
    CHAIN_ID: int = int(os.getenv("CHAIN_ID", "31337"))
    EVIDENCE_CONTRACT_ADDRESS: str = os.getenv("EVIDENCE_CONTRACT_ADDRESS", "")
    DEPLOYER_PRIVATE_KEY: str = os.getenv("DEPLOYER_PRIVATE_KEY", "")
    ADMIN_PRIVATE_KEY: str = os.getenv("ADMIN_PRIVATE_KEY", "")
    POLICE_PRIVATE_KEY: str = os.getenv("POLICE_PRIVATE_KEY", "")
    FORENSIC_PRIVATE_KEY: str = os.getenv("FORENSIC_PRIVATE_KEY", "")
    COURT_PRIVATE_KEY: str = os.getenv("COURT_PRIVATE_KEY", "")
    INVESTIGATOR_PRIVATE_KEY: str = os.getenv("INVESTIGATOR_PRIVATE_KEY", "")


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    DEBUG: bool = True


class TestingConfig(BaseConfig):
    """Automated test configuration."""

    TESTING: bool = True
    DEMO_MODE: bool = True
    RATELIMIT_ENABLED: bool = False
    DATABASE_URL: str = "sqlite:///:memory:"


class ProductionConfig(BaseConfig):
    """Hardened production configuration."""

    DEBUG: bool = False
    DEMO_MODE: bool = _parse_bool(os.getenv("DEMO_MODE"), default=False)


CONFIG_MAP: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
