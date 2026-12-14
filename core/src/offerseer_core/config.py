"""Where OfferSeer keeps its data. Everything stays on this device."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "OfferSeer"
DATA_DIR_ENV = "OFFERSEER_DATA_DIR"


@dataclass(frozen=True)
class Paths:
    data_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "offerseer.sqlite3"

    @property
    def blobs_dir(self) -> Path:
        return self.data_dir / "blobs"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure(self) -> Paths:
        for d in (self.data_dir, self.blobs_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)
        return self


def resolve_paths(data_dir: str | os.PathLike[str] | None = None) -> Paths:
    """Data folder: explicit argument, then $OFFERSEER_DATA_DIR, then the OS default.

    OS default: ~/.local/share/OfferSeer on Linux, %LOCALAPPDATA%\\OfferSeer on Windows.
    """
    chosen = data_dir or os.environ.get(DATA_DIR_ENV) or user_data_dir(APP_NAME, appauthor=False)
    return Paths(Path(chosen).expanduser().resolve())
