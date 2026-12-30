"""create fix_runs

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fix_runs",
        sa.Column(
            "analysis_id",
            sa.Uuid(),
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.String(500)),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON()),
        sa.Column("usage", sa.JSON()),
    )


def downgrade() -> None:
    op.drop_table("fix_runs")
