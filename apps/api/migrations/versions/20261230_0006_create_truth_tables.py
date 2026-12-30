"""create real_results, locked_predictions and calibration_runs

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "real_results",
        sa.Column("analysis_id", sa.Uuid(), primary_key=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
    )
    op.create_table(
        "locked_predictions",
        sa.Column("analysis_id", sa.Uuid(), primary_key=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("prediction", sa.JSON(), nullable=False),
    )
    op.create_table(
        "calibration_runs",
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("calibration", sa.JSON(), nullable=False),
        sa.Column("evaluation", sa.JSON(), nullable=False),
        sa.Column("in_use", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("calibration_runs")
    op.drop_table("locked_predictions")
    op.drop_table("real_results")
