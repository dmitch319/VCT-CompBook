"""The trained comp model

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-19

`vct-pipeline train` writes one row: what the API serves (each comp's value adjusted for
team strength, team Elo ratings, how the model scored on held-out events) and the fitted
coefficients. Training replaces the row, since it can always be rebuilt from the matches.

trained_on identifies the maps and code the model was fitted with, so a sync that stored
nothing new doesn't train again.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE comp_models (
            id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            trained_at timestamptz NOT NULL DEFAULT now(),
            trained_on text        NOT NULL,
            payload    jsonb       NOT NULL
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE comp_models;")
