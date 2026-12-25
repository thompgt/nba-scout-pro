"""Build manifest: one record per gold build, tying its tables together under a single build ID.

Layout: lake/builds/<build_id>.json

Every gold table is its own Iceberg snapshot, so on their own the tables do not say which build they belong to.
The manifest lists the exact snapshot and row count of each one, the silver snapshots they came from and the
MLflow run. It is written last, after every table is saved: a build that fails midway leaves no manifest, and
publish keeps using the previous complete build.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from .config import Settings, safe_child

log = logging.getLogger(__name__)
BUILD_ID = re.compile(r"^\d{8}T\d{12}Z-[0-9a-f]{6}$")


class BuildNotPublishable(RuntimeError):
    """There is no complete build, or the latest one is held."""


@dataclass(frozen=True)
class TableVersion:
    snapshot_id: int | None  # None: the table has never been written (no rows)
    rows: int


@dataclass(frozen=True)
class Manifest:
    build_id: str
    created_at: str
    gold: dict[str, TableVersion]
    silver: dict[str, int | None]
    mlflow_run_id: str | None = None
    held_reason: str | None = None  # set when a build fails its quality limits: publish then refuses it

    @property
    def rows(self) -> dict[str, int]:
        return {name: t.rows for name, t in self.gold.items()}


def new_build_id(now: datetime | None = None) -> str:
    """UTC time plus a random suffix: unique, and sorts by age."""
    return f"{(now or datetime.now(UTC)).strftime('%Y%m%dT%H%M%S%fZ')}-{secrets.token_hex(3)}"


def _path(settings: Settings, build_id: str) -> Path:
    if not BUILD_ID.fullmatch(build_id):
        raise ValueError(f"Invalid build id {build_id!r}")
    return safe_child(settings.builds_root, f"{build_id}.json")


def save_manifest(settings: Settings, manifest: Manifest) -> Path:
    out = _path(settings, manifest.build_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(manifest), indent=2), encoding="utf-8")
    tmp.replace(out)  # atomic: a manifest is either complete or absent
    log.info("build %s: manifest saved", manifest.build_id)
    return out


def load_manifest(settings: Settings, build_id: str) -> Manifest:
    data = json.loads(_path(settings, build_id).read_text(encoding="utf-8"))
    data["gold"] = {name: TableVersion(**t) for name, t in data["gold"].items()}
    return Manifest(**data)


def publishable_manifest(settings: Settings) -> Manifest:
    """The latest complete build, unless it is held. A held build is never skipped silently for an older one:
    the older one is what is already live."""
    ids = sorted(p.stem for p in settings.builds_root.glob("*.json") if BUILD_ID.fullmatch(p.stem))
    if not ids:
        raise BuildNotPublishable("No complete gold build found; run `python -m pipeline gold` first")
    manifest = load_manifest(settings, ids[-1])
    if manifest.held_reason:
        raise BuildNotPublishable(f"Build {manifest.build_id} is held: {manifest.held_reason}")
    return manifest
