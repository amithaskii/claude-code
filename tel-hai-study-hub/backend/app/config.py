"""Runtime configuration, read from environment variables.

Secrets (API keys) are only ever read from the environment. Moodle passwords
are never read, requested or stored by this application.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_MOODLE_URL = "https://moodle.telhai.ac.il"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    moodle_url: str = DEFAULT_MOODLE_URL
    allowed_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "study_hub.sqlite3"

    @property
    def documents_dir(self) -> Path:
        return self.data_dir / "documents"

    @classmethod
    def from_env(cls) -> Settings:
        raw_dir = os.environ.get("TELHAI_DATA_DIR", str(PROJECT_ROOT / "data"))
        origins = os.environ.get("TELHAI_ALLOWED_ORIGINS")
        return cls(
            data_dir=Path(raw_dir).expanduser().resolve(),
            moodle_url=os.environ.get("TELHAI_MOODLE_URL", DEFAULT_MOODLE_URL).rstrip("/"),
            allowed_origins=tuple(o.strip() for o in origins.split(",")) if origins else cls.allowed_origins,
        )
