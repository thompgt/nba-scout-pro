"""Postgres connection strings: read from the environment, never logged, TLS enforced.

The only exception to TLS is a database on this machine, or in the same Compose network, that asks for it explicitly
with sslmode=disable.
"""
from __future__ import annotations

import os

from sqlalchemy.engine import URL, make_url

SAFE_SSL = {"require", "verify-ca", "verify-full"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_local(host: str | None) -> bool:
    """This machine, or a container in the same Compose network: those host names have no dot."""
    return bool(host) and (host in LOCAL_HOSTS or not set(host) & {".", ":"})


def postgres_url(*env_names: str) -> URL:
    """The first of these environment variables that is set, as a psycopg2 URL."""
    raw = next((v for v in map(os.getenv, env_names) if v), None)
    if not raw:
        raise RuntimeError(f"Set {' or '.join(env_names)}")
    url = make_url(raw)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError(f"{' or '.join(env_names)} must be a postgresql:// URL")
    sslmode = url.query.get("sslmode")
    local_opt_out = sslmode == "disable" and is_local(url.host)
    if sslmode not in SAFE_SSL and not local_opt_out:
        url = url.update_query_dict({"sslmode": "require"})
    if url.drivername == "postgresql":  # SQLAlchemy 2.1 defaults to psycopg 3; we ship psycopg2
        url = url.set(drivername="postgresql+psycopg2")
    return url
