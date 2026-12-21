"""add investigation type classification

Revision ID: d86d30049e22
Revises: ce1101653c8e
Create Date: 2026-12-21 13:44:05.616974

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd86d30049e22'
down_revision: str | Sequence[str] | None = 'ce1101653c8e'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "investigations",
        sa.Column(
            "investigation_type",
            sa.String(length=20),
            sa.CheckConstraint(
                "investigation_type IN ('legacy', 'simulation', 'custom')",
                name="valid_investigation_type",
            ),
            nullable=False,
            server_default="legacy",
        ),
    )

    op.execute(
        """
        UPDATE investigations
        SET investigation_type = 'simulation'
        WHERE id IN (
            SELECT investigation_id
            FROM scenario_sessions
        )
        """
    )


def downgrade() -> None:
    """Prevent destructive removal of investigation classifications."""
    raise RuntimeError(
        "Destructive downgrade is disabled. Restore a verified backup instead."
    )
