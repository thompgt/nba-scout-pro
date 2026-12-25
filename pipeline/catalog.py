"""Iceberg catalog: pyiceberg SqlCatalog backed by a local SQLite file, warehouse on local disk.

Free and serverless. Swap to a Postgres-backed SqlCatalog or a REST catalog later without code changes
elsewhere by editing this module only.
"""
from __future__ import annotations

import pyarrow as pa
from pyiceberg.catalog import Catalog
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.exceptions import NamespaceAlreadyExistsError, NoSuchTableError
from pyiceberg.expressions import BooleanExpression
from pyiceberg.table import Table

from .config import Settings

NAMESPACES = ("silver", "gold")


def get_catalog(settings: Settings) -> Catalog:
    settings.warehouse_root.mkdir(parents=True, exist_ok=True)
    catalog = SqlCatalog(
        settings.catalog_name,
        uri=f"sqlite:///{settings.catalog_db.as_posix()}",
        warehouse=settings.warehouse_root.as_posix(),  # plain path: file:// URIs break on Windows
    )
    for ns in NAMESPACES:
        try:
            catalog.create_namespace(ns)
        except NamespaceAlreadyExistsError:
            pass
    return catalog


def _load_or_create(catalog: Catalog, identifier: str, schema: pa.Schema, partition_by: str | None) -> Table:
    try:
        table = catalog.load_table(identifier)
    except NoSuchTableError:
        table = catalog.create_table(identifier, schema=schema)
        if partition_by:
            with table.update_spec() as spec:
                spec.add_identity(partition_by)
        return table
    # Additive schema evolution only: new columns are added, existing ones are never dropped or retyped.
    with table.update_schema() as update:
        update.union_by_name(schema)
    return table


def snapshot_id(table: Table) -> int | None:
    snap = table.current_snapshot()
    return snap.snapshot_id if snap else None


def snapshot_ids(catalog: Catalog, identifiers: list[str]) -> dict[str, int | None]:
    """Current Iceberg snapshot id of each table that exists: the exact data version."""
    return {i: snapshot_id(catalog.load_table(i)) for i in identifiers if catalog.table_exists(i)}


def write_table(
    catalog: Catalog,
    identifier: str,
    data: pa.Table,
    *,
    partition_by: str | None = None,
    overwrite_filter: BooleanExpression | None = None,
) -> Table:
    """Create the table if needed, then atomically replace the rows matching overwrite_filter
    (or the whole table when no filter is given). Each call is one Iceberg snapshot."""
    table = _load_or_create(catalog, identifier, data.schema, partition_by)
    if overwrite_filter is None:
        table.overwrite(data)
    else:
        table.overwrite(data, overwrite_filter=overwrite_filter)
    return table
