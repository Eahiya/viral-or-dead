"""store step results and progress

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "step_results",
        sa.Column(
            "analysis_id",
            sa.Uuid(),
            sa.ForeignKey("analyses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("step", sa.String(20), primary_key=True),
        sa.Column("version", sa.String(100), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
    )
    op.add_column("analyses", sa.Column("progress", sa.Float(), nullable=False, server_default="0"))
    op.alter_column("analyses", "progress", server_default=None)
    # Finished reports from before this version lack most measurements. The video is still there,
    # so offer to run them again instead of showing half a report.
    op.execute(
        "UPDATE analyses SET status = 'failed', stage = NULL, features = NULL, prediction = NULL, "
        "error = 'This report was made by an earlier version. Run the analysis again.' "
        "WHERE status = 'done'"
    )


def downgrade() -> None:
    op.drop_column("analyses", "progress")
    op.drop_table("step_results")
