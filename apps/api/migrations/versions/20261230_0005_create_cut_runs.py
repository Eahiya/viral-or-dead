"""create cut_runs

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cut_runs",
        sa.Column(
            "analysis_id",
            sa.Uuid(),
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("stage", sa.String(20)),
        sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("error", sa.String(500)),
        sa.Column("prediction", sa.JSON()),
        sa.Column("comparison", sa.JSON()),
    )


def downgrade() -> None:
    op.drop_table("cut_runs")
