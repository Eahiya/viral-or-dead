"""add the score and verdict to stored predictions

Revision ID: 0003
Revises: 0002
"""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ANALYSES = sa.table(
    "analyses",
    sa.column("id", sa.Uuid()),
    sa.column("prediction", sa.JSON(none_as_null=True)),
)


def predictions() -> list[sa.Row[Any]]:
    rows = sa.select(ANALYSES.c.id, ANALYSES.c.prediction).where(ANALYSES.c.prediction.is_not(None))
    return [row for row in op.get_bind().execute(rows) if row.prediction]


def save(row_id: object, prediction: dict[str, Any]) -> None:
    op.get_bind().execute(
        sa.update(ANALYSES).where(ANALYSES.c.id == row_id).values(prediction=prediction)
    )


def upgrade() -> None:
    # The curve does not change, so the score can be worked out from what is stored. The limits are
    # those of heuristic-2 when this was written.
    for row in predictions():
        score = row.prediction["average_watch"] / row.prediction["points"][-1]["time"]
        verdict = "viral" if score >= 0.55 else "survives" if score >= 0.35 else "dead"
        save(row.id, {**row.prediction, "score": round(score, 4), "verdict": verdict})


def downgrade() -> None:
    for row in predictions():
        kept = {k: v for k, v in row.prediction.items() if k not in ("score", "verdict")}
        save(row.id, kept)
