"""Build manifest: one record per gold build, tying its tables together under a single build ID.

Layout: lake/builds/<build_id>.json

Every gold table is its own Iceberg snapshot, so on their own the tables do not say which build they belong to.
The manifest lists the exact snapshot and row count of each one, the silver snapshots they came from and the
MLflow run. It is written last, after every table is saved: a build that fails midway leaves no manifest, and
publish keeps using the previous complete build.

A build that breaks a data quality limit (pipeline/quality.py) is saved as held: publish refuses it until it is released
by name or a newer build passes.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
from dataclasses import asdict, dataclass, field, replace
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
    held_reason: str | None = None  # the quality limits this build broke: publish refuses it
    quality: dict[str, dict[str, float]] = field(default_factory=dict)  # what was measured, per season
    released_reason: str | None = None  # why a person let a held build through; held_reason stays as the record
    released_at: str | None = None

    @property
    def blocked(self) -> bool:
        return bool(self.held_reason) and not self.released_reason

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


def _build_ids(settings: Settings) -> list[str]:
    return sorted(p.stem for p in settings.builds_root.glob("*.json") if BUILD_ID.fullmatch(p.stem))


def last_good_manifest(settings: Settings) -> Manifest | None:
    """The newest build that may be published: what a new build is compared with."""
    manifests = (load_manifest(settings, i) for i in reversed(_build_ids(settings)))
    return next((m for m in manifests if not m.blocked), None)


def release_build(settings: Settings, build_id: str, reason: str) -> Manifest:
    """Let one held build be published anyway. It applies to this build only: the next one is checked afresh."""
    if not reason.strip():
        raise ValueError("A release needs a reason")
    ids = _build_ids(settings)
    if build_id not in ids:
        raise BuildNotPublishable(f"There is no build {build_id}")
    if build_id != ids[-1]:
        raise BuildNotPublishable(f"Build {build_id} is not the latest ({ids[-1]}), so it would not be published")
    manifest = load_manifest(settings, build_id)
    if not manifest.blocked:
        raise BuildNotPublishable(f"Build {build_id} is not held")
    manifest = replace(manifest, released_reason=reason.strip(), released_at=datetime.now(UTC).isoformat())
    save_manifest(settings, manifest)
    log.warning("build %s: released (%s) although it broke a limit: %s", build_id, reason.strip(), manifest.held_reason)
    return manifest


def publishable_manifest(settings: Settings) -> Manifest:
    """The latest complete build, unless it is held. A held build is never skipped silently for an older one:
    the older one is what is already live."""
    ids = _build_ids(settings)
    if not ids:
        raise BuildNotPublishable("No complete gold build found; run `python -m pipeline gold` first")
    manifest = load_manifest(settings, ids[-1])
    if manifest.blocked:
        raise BuildNotPublishable(
            f"Build {manifest.build_id} is held, so the published data was left as it is. {manifest.held_reason}. "
            f"Fix the data and build again, or, if the data is right, run "
            f'`python -m pipeline release --build {manifest.build_id} --reason "..."` and then publish')
    return manifest
