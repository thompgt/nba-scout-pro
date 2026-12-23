"""Silver data contracts. One column spec drives both the Pandera schema (validation)
and the Arrow schema (the Iceberg table type), so the two cannot drift apart."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandera.pandas as pa
import pyarrow as arrow


@dataclass(frozen=True)
class Col:
    raw: str | None  # column name in the bronze file; None = derived in silver
    name: str
    kind: str  # int | float | str | date
    nullable: bool = False
    checks: list = field(default_factory=list)


NONNEG = [pa.Check.ge(0)]
PCT = [pa.Check.in_range(0, 1)]
POS_ID = [pa.Check.gt(0)]

_ARROW = {"int": arrow.int64(), "float": arrow.float64(), "str": arrow.string(), "date": arrow.date32()}
_PANDERA = {"int": "int64", "float": "float64", "str": str, "date": "datetime64[ns]"}

SEASON_COL = Col(None, "season", "str", checks=[pa.Check.str_matches(r"^\d{4}-\d{2}$")])
INGESTED_COL = Col(None, "_ingested_at", "str")

COUNTING = ["FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "TOV", "STL", "BLK", "PF", "PTS"]

PLAYER_SEASON_BASE = [
    Col("PLAYER_ID", "player_id", "int", checks=POS_ID),
    SEASON_COL,
    Col("PLAYER_NAME", "player_name", "str"),
    Col("TEAM_ID", "team_id", "int", checks=POS_ID),
    Col("TEAM_ABBREVIATION", "team_abbreviation", "str", checks=[pa.Check.str_matches(r"^[A-Z]{2,4}$")]),
    Col("AGE", "age", "float", nullable=True, checks=[pa.Check.in_range(15, 50)]),
    Col("GP", "gp", "int", checks=NONNEG),
    Col("MIN", "min_total", "float", checks=NONNEG),
    *[Col(c, c.lower(), "int", checks=NONNEG) for c in COUNTING],
    Col("FG_PCT", "fg_pct", "float", nullable=True, checks=PCT),
    Col("FG3_PCT", "fg3_pct", "float", nullable=True, checks=PCT),
    Col("FT_PCT", "ft_pct", "float", nullable=True, checks=PCT),
    Col("PLUS_MINUS", "plus_minus", "float"),
    INGESTED_COL,
]

PLAYER_SEASON_ADVANCED = [
    Col("PLAYER_ID", "player_id", "int", checks=POS_ID),
    SEASON_COL,
    Col("POSS", "poss", "int", checks=NONNEG),
    Col("PACE", "pace", "float", nullable=True, checks=NONNEG),
    Col("OFF_RATING", "off_rating", "float", nullable=True, checks=NONNEG),
    Col("DEF_RATING", "def_rating", "float", nullable=True, checks=NONNEG),
    Col("NET_RATING", "net_rating", "float", nullable=True),
    Col("TS_PCT", "ts_pct", "float", nullable=True, checks=[pa.Check.in_range(0, 1.5)]),
    Col("EFG_PCT", "efg_pct", "float", nullable=True, checks=[pa.Check.in_range(0, 1.5)]),
    Col("USG_PCT", "usg_pct", "float", nullable=True, checks=PCT),
    Col("AST_PCT", "ast_pct", "float", nullable=True, checks=PCT),
    Col("OREB_PCT", "oreb_pct", "float", nullable=True, checks=PCT),
    Col("DREB_PCT", "dreb_pct", "float", nullable=True, checks=PCT),
    Col("REB_PCT", "reb_pct", "float", nullable=True, checks=PCT),
    Col("PIE", "pie", "float", nullable=True),
    INGESTED_COL,
]

PLAYER_GAME_LOGS = [
    Col("PLAYER_ID", "player_id", "int", checks=POS_ID),
    Col("GAME_ID", "game_id", "str", checks=[pa.Check.str_matches(r"^\d{10}$")]),
    SEASON_COL,
    Col("GAME_DATE", "game_date", "date"),
    Col("TEAM_ID", "team_id", "int", checks=POS_ID),
    Col("TEAM_ABBREVIATION", "team_abbreviation", "str"),
    Col("MATCHUP", "matchup", "str"),
    Col("WL", "wl", "str", nullable=True, checks=[pa.Check.isin(["W", "L"])]),
    Col("MIN", "min", "float", checks=[pa.Check.in_range(0, 70)]),
    *[Col(c, c.lower(), "int", checks=NONNEG) for c in COUNTING],
    Col("PLUS_MINUS", "plus_minus", "float", nullable=True),
    INGESTED_COL,
]


SHOTS = [
    Col("GAME_ID", "game_id", "str", checks=[pa.Check.str_matches(r"^\d{10}$")]),
    Col("GAME_EVENT_ID", "game_event_id", "int", checks=NONNEG),
    SEASON_COL,
    Col("GAME_DATE", "game_date", "date"),
    Col("PLAYER_ID", "player_id", "int", checks=POS_ID),
    Col("TEAM_ID", "team_id", "int", checks=POS_ID),
    Col("PERIOD", "period", "int", checks=[pa.Check.in_range(1, 10)]),
    Col("SHOT_TYPE", "shot_type", "str", checks=[pa.Check.isin(["2PT Field Goal", "3PT Field Goal"])]),
    Col("SHOT_ZONE_BASIC", "shot_zone_basic", "str"),
    Col("SHOT_DISTANCE", "shot_distance", "int", checks=[pa.Check.in_range(0, 100)]),
    Col("LOC_X", "loc_x", "int", checks=[pa.Check.in_range(-260, 260)]),
    Col("LOC_Y", "loc_y", "int", checks=[pa.Check.in_range(-60, 900)]),
    Col("SHOT_MADE_FLAG", "shot_made", "int", checks=[pa.Check.isin([0, 1])]),
    INGESTED_COL,
]


@dataclass(frozen=True)
class TableContract:
    endpoint: str
    identifier: str
    columns: list[Col]
    unique_key: list[str]
    row_checks: list = field(default_factory=list)

    def arrow_schema(self) -> arrow.Schema:
        return arrow.schema([arrow.field(c.name, _ARROW[c.kind], nullable=c.nullable) for c in self.columns])

    def pandera_schema(self) -> pa.DataFrameSchema:
        return pa.DataFrameSchema(
            {c.name: pa.Column(_PANDERA[c.kind], checks=c.checks, nullable=c.nullable) for c in self.columns},
            checks=self.row_checks,
            unique=self.unique_key,
            strict=True,
            coerce=True,
        )


_SHOT_CHECKS = [
    pa.Check(lambda d: (d["fgm"] <= d["fga"]).all(), error="fgm > fga"),
    pa.Check(lambda d: (d["fg3m"] <= d["fg3a"]).all(), error="fg3m > fg3a"),
    pa.Check(lambda d: (d["ftm"] <= d["fta"]).all(), error="ftm > fta"),
    pa.Check(lambda d: (d["oreb"] + d["dreb"] == d["reb"]).all(), error="oreb + dreb != reb"),
]

CONTRACTS = {
    c.endpoint: c
    for c in [
        TableContract("player_season_base", "silver.player_season_base", PLAYER_SEASON_BASE,
                      ["player_id", "season"], _SHOT_CHECKS),
        TableContract("player_season_advanced", "silver.player_season_advanced", PLAYER_SEASON_ADVANCED,
                      ["player_id", "season"]),
        TableContract("player_game_logs", "silver.player_game_logs", PLAYER_GAME_LOGS,
                      ["player_id", "game_id"], _SHOT_CHECKS),
        TableContract("shots", "silver.shots", SHOTS, ["game_id", "game_event_id"]),
    ]
}
