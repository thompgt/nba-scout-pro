import pytest

from pipeline.db import postgres_url


@pytest.mark.parametrize("url,sslmode", [
    ("postgresql://u:p@db.neon.tech/x", "require"),
    ("postgresql://u:p@db.neon.tech/x?sslmode=disable", "require"),  # TLS can't be turned off for a remote host
    ("postgresql://u:p@localhost.evil.com/x?sslmode=disable", "require"),
    ("postgresql://u:p@db.neon.tech/x?sslmode=verify-full", "verify-full"),
    ("postgresql://u:p@localhost/x", "require"),  # a local database has to ask
    ("postgresql://u:p@127.0.0.1/x?sslmode=disable", "disable"),
    ("postgresql://u:p@db/x?sslmode=disable", "disable"),  # a container in the same Compose network
    ("postgresql://u:p@db/x", "require"),
    ("postgresql://u:p@[2001:db8::1]/x?sslmode=disable", "require"),
])
def test_tls_is_enforced_except_for_a_local_opt_out(monkeypatch, url, sslmode):
    monkeypatch.setenv("SOME_URL", url)
    assert postgres_url("SOME_URL").query["sslmode"] == sslmode


def test_first_set_variable_wins_and_missing_is_an_error(monkeypatch):
    monkeypatch.delenv("FIRST_URL", raising=False)
    monkeypatch.delenv("SECOND_URL", raising=False)
    with pytest.raises(RuntimeError, match="FIRST_URL or SECOND_URL"):
        postgres_url("FIRST_URL", "SECOND_URL")
    monkeypatch.setenv("SECOND_URL", "postgresql://u:p@h/second")
    assert postgres_url("FIRST_URL", "SECOND_URL").database == "second"


def test_other_databases_are_rejected(monkeypatch):
    monkeypatch.setenv("SOME_URL", "mysql://u:p@h/x")
    with pytest.raises(RuntimeError, match="postgresql"):
        postgres_url("SOME_URL")
