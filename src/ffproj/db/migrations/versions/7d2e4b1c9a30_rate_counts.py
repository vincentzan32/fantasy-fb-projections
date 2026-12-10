"""rate counts

Counters for the rate limits shared by every server instance (on a serverless host each
instance has its own memory, so in-memory buckets alone don't hold).

Revision ID: 7d2e4b1c9a30
Revises: 5c0f3e2a9b71
Create Date: 2026-12-10 22:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7d2e4b1c9a30"
down_revision: str | Sequence[str] | None = "5c0f3e2a9b71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_counts",
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column("window_start", sa.BigInteger(), nullable=False),
        sa.Column("count", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("key", "window_start"),
    )


def downgrade() -> None:
    op.drop_table("rate_counts")
