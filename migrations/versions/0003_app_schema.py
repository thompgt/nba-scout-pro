"""The `app` schema, for data the application writes (saved reports, answers, feedback).

Kept apart from `gold`, which every publish replaces. Its tables arrive with the features that use them.
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("create schema if not exists app")


def downgrade() -> None:
    raise NotImplementedError("Forward only")
