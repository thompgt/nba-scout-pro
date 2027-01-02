"""Pipeline entry point.

    python -m pipeline run                 # ingest 2 most recent seasons with data -> silver -> gold -> Neon
    python -m pipeline run --no-publish    # everything except the Neon publish
    python -m pipeline run --season 2024-25 --season 2023-24
    python -m pipeline gold                # rebuild gold from existing silver (no API calls)
    python -m pipeline pbp --season 2025-26 [--limit 50]   # play-by-play, one call per game; resumable
    python -m pipeline evaluate --season 2025-26   # score the impact ratings on games they have not seen
    python -m pipeline release --build <id> --reason "..."   # let a held build be published (publish is separate)
    python -m pipeline sample              # fill an empty local database with an invented season
"""
from __future__ import annotations

import argparse
import logging
import warnings

from .bronze import ingest_recent, ingest_season
from .build import BuildNotPublishable, release_build
from .catalog import get_catalog
from .config import get_settings, validate_season
from .evaluate import evaluate_season
from .gold import build_gold
from .pbp import ingest_pbp, season_game_ids
from .publish import publish
from .sample import publish_sample
from .silver import build_silver

# pyiceberg warns when an overwrite filter matches nothing (first load of a partition): expected.
warnings.filterwarnings("ignore", message="Delete operation did not match any records")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pipeline")
    parser.add_argument("command", choices=["run", "gold", "publish", "pbp", "evaluate", "sample", "release"])
    parser.add_argument("--season", action="append", type=validate_season,
                        help="Season(s) to ingest, e.g. 2024-25. Default: the 2 most recent seasons with data.")
    parser.add_argument("--no-publish", action="store_true", help="Skip publishing gold to Neon")
    parser.add_argument("--limit", type=int, help="pbp only: fetch at most this many new games")
    parser.add_argument("--build", help="release only: the id of the held build")
    parser.add_argument("--reason", help="release only: why this build may be published; kept in its manifest")
    args = parser.parse_args(argv)
    if args.command == "release" and not (args.build and args.reason and args.reason.strip()):
        parser.error("release needs --build and --reason")
    if args.command != "release" and (args.build or args.reason):
        parser.error("--build and --reason only apply to release")
    if args.command in ("pbp", "evaluate") and not args.season:
        parser.error(f"{args.command} needs --season")
    if args.limit is not None and (args.command != "pbp" or args.limit < 1):
        parser.error("--limit must be at least 1 and only applies to pbp")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "urllib3", "dbt"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    if args.command == "sample":  # its own temporary lake: never the real one
        publish_sample()
        return
    settings = get_settings()
    if args.command == "release":
        try:
            release_build(settings, args.build, args.reason)
        except (BuildNotPublishable, ValueError) as e:
            raise SystemExit(str(e)) from e
        return
    if args.command == "pbp":
        for season in args.season:
            ingest_pbp(settings, season, season_game_ids(settings, season), args.limit)
        return
    catalog = get_catalog(settings)
    if args.command == "evaluate":
        for season in args.season:
            evaluate_season(settings, catalog, season)
        return

    if args.command == "run":
        if args.season:
            seasons = [s for s in args.season if ingest_season(settings, s) is not None]
        else:
            seasons = ingest_recent(settings)
        for season in seasons:
            build_silver(settings, catalog, season)
    if args.command in ("run", "gold"):
        build_gold(settings, catalog)
    if args.command == "publish" or (args.command == "run" and not args.no_publish):
        try:
            publish(settings, catalog)
        except BuildNotPublishable as e:
            raise SystemExit(str(e)) from e


if __name__ == "__main__":
    main()
