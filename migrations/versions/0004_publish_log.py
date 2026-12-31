"""publish_log: one row per publish, saying which build is live and exactly what it was made from."""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        create table gold.publish_log (
            publish_id bigint generated always as identity primary key,
            published_at timestamptz not null default now(),
            build_id text not null,
            row_counts jsonb not null,
            gold_snapshots jsonb not null,
            silver_snapshots jsonb not null,
            mlflow_run_id text
        )
    """)


def downgrade() -> None:
    raise NotImplementedError("Forward only")
