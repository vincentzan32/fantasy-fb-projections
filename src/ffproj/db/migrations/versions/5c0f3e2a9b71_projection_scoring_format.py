"""projection scoring format

Projections are stored per scoring format (ppr, half, std) so leagues of any format get
their own numbers. Existing rows are full PPR.

Revision ID: 5c0f3e2a9b71
Revises: 483fc9ba71e2
Create Date: 2026-12-10 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c0f3e2a9b71"
down_revision: str | Sequence[str] | None = "483fc9ba71e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "projections_player_id_season_week_model_version_key"
NEW = "projections_player_id_season_week_scoring_model_version_key"


def upgrade() -> None:
    op.add_column("projections", sa.Column("scoring", sa.String(length=4),
                                           server_default="ppr", nullable=False))
    op.drop_constraint(OLD, "projections", type_="unique")
    op.create_unique_constraint(NEW, "projections",
                                ["player_id", "season", "week", "scoring", "model_version"])


def downgrade() -> None:
    # Only full-PPR rows fit the old unique key.
    op.execute("delete from projections where scoring <> 'ppr'")
    op.drop_constraint(NEW, "projections", type_="unique")
    op.create_unique_constraint(OLD, "projections",
                                ["player_id", "season", "week", "model_version"])
    op.drop_column("projections", "scoring")
