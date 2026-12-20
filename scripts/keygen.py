"""Generate cryptographically secure secrets for `.env` (SECRET_KEY, JWT_SECRET_KEY, AES_MASTER_KEY)."""

from __future__ import annotations

import argparse
import secrets
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def generate_keys() -> dict[str, str]:
    """Return freshly generated 256-bit hex secrets."""
    return {
        "SECRET_KEY": secrets.token_hex(32),
        "JWT_SECRET_KEY": secrets.token_hex(32),
        "AES_MASTER_KEY": secrets.token_hex(32),
    }


def update_env_file(env_path: Path, example_path: Path) -> Path:
    """Create `.env` from `.env.example` if missing and populate generated keys."""
    if not env_path.exists():
        if not example_path.exists():
            raise FileNotFoundError(f"Missing template file: {example_path}")
        env_path.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")

    keys = generate_keys()
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated_lines: list[str] = []
    seen: set[str] = set()
    for line in lines:
        matched = False
        for k, v in keys.items():
            if line.startswith(f"{k}="):
                updated_lines.append(f"{k}={v}")
                seen.add(k)
                matched = True
                break
        if not matched:
            updated_lines.append(line)

    for k, v in keys.items():
        if k not in seen:
            updated_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    return env_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate local .env cryptographic keys.")
    parser.add_argument(
        "--write-env",
        action="store_true",
        help="Write generated keys into .env (creating it from .env.example if needed).",
    )
    args = parser.parse_args()

    if args.write_env:
        target = update_env_file(ROOT_DIR / ".env", ROOT_DIR / ".env.example")
        print(f"Updated secrets in {target}")
    else:
        for k, v in generate_keys().items():
            print(f"{k}={v}")


if __name__ == "__main__":
    main()
