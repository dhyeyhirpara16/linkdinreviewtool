from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    base_dir: Path
    host: str
    port: int
    openai_api_key: str
    openai_model: str
    db_path: Path


def _load_dotenv(dotenv_path: Path) -> None:
    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(base_dir: Path | None = None) -> AppConfig:
    resolved_base = (base_dir or Path(__file__).resolve().parent.parent).resolve()
    _load_dotenv(resolved_base / ".env")

    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8000"))
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    openai_model = os.getenv("OPENAI_MODEL", "gpt-5-mini").strip() or "gpt-5-mini"
    db_path = resolved_base / "instance" / "linkedin_review_store.db"

    return AppConfig(
        base_dir=resolved_base,
        host=host,
        port=port,
        openai_api_key=openai_api_key,
        openai_model=openai_model,
        db_path=db_path,
    )
