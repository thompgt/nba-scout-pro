"""Central configuration. Everything comes from environment variables; nothing secret lives in code."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent
SEASON_RE = re.compile(r"^(\d{4})-(\d{2})$")


def validate_season(season: str) -> str:
    """Accept only 'YYYY-YY' with consecutive years, e.g. '2023-24'.

    The season ends up in file paths and Iceberg filters, so it is strictly validated.
    """
    m = SEASON_RE.fullmatch(season)
    if not m:
        raise ValueError(f"Invalid season {season!r}; expected format 'YYYY-YY'")
    start, end = int(m.group(1)), int(m.group(2))
    if (start + 1) % 100 != end or not 1996 <= start <= 2100:
        raise ValueError(f"Invalid season {season!r}; years must be consecutive and >= 1996-97")
    return season


@dataclass(frozen=True)
class Settings:
    lake_root: Path
    catalog_name: str = "nba"

    @property
    def bronze_root(self) -> Path:
        return self.lake_root / "bronze"

    @property
    def warehouse_root(self) -> Path:
        return self.lake_root / "warehouse"

    @property
    def builds_root(self) -> Path:
        return self.lake_root / "builds"

    @property
    def catalog_db(self) -> Path:
        return self.lake_root / "catalog.db"

    @property
    def duckdb_path(self) -> Path:
        return self.lake_root / "nba.duckdb"


def get_settings() -> Settings:
    root = Path(os.getenv("NBA_LAKE_ROOT", REPO_ROOT / "lake")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return Settings(lake_root=root)


def safe_child(root: Path, *parts: str) -> Path:
    """Join path parts under root and refuse anything that escapes it."""
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Path {path} escapes lake root {root}")
    return path
