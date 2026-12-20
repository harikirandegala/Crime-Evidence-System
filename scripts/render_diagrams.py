"""Render PlantUML sources in `diagrams/*.puml` to SVG and PNG via Kroki."""

from __future__ import annotations

from pathlib import Path

import requests

DIAGRAMS_DIR = Path(__file__).resolve().parents[1] / "diagrams"
KROKI_BASE = "https://kroki.io/plantuml"


def main() -> int:
    puml_files = sorted(DIAGRAMS_DIR.glob("*.puml"))
    if not puml_files:
        print("No .puml files found.")
        return 1

    for puml in puml_files:
        source = puml.read_text(encoding="utf-8")
        for fmt in ("svg", "png"):
            resp = requests.post(
                f"{KROKI_BASE}/{fmt}",
                data=source.encode("utf-8"),
                headers={"Content-Type": "text/plain"},
                timeout=20,
            )
            resp.raise_for_status()
            out_path = puml.with_suffix(f".{fmt}")
            out_path.write_bytes(resp.content)
            print(f"Rendered {out_path.name} ({len(resp.content)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
