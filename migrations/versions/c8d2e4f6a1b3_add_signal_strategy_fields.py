"""add_signal_strategy_fields

Revision ID: c8d2e4f6a1b3
Revises: b7c1c9d3e4f5
Create Date: 2026-11-29 20:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c8d2e4f6a1b3"
down_revision: Union[str, Sequence[str], None] = "b7c1c9d3e4f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# New Signal columns introduced with the multi-strategy engine.  Existing
# databases were created before these fields existed, and create_all() never
# alters existing tables.
_COLUMNS = (
    ("strategy", sa.String(length=40), "trend_following"),
    ("regime", sa.String(length=30), "uncertain"),
    ("regime_confidence", sa.Float(), "0.0"),
    ("confidence", sa.Float(), "0.0"),
    ("indicators", sa.Text(), "{}"),
    ("rejection_reasons", sa.Text(), ""),
)


def _existing_columns() -> set[str]:
    bind = op.get_bind()
    return {column["name"] for column in sa.inspect(bind).get_columns("signals")}


def upgrade() -> None:
    """Add the strategy/regime metadata columns to signals."""
    existing = _existing_columns()
    for name, column_type, default in _COLUMNS:
        if name in existing:
            continue
        with op.batch_alter_table("signals", schema=None) as batch_op:
            batch_op.add_column(
                sa.Column(name, column_type, nullable=False, server_default=default)
            )


def downgrade() -> None:
    """Remove the strategy/regime metadata columns from signals."""
    existing = _existing_columns()
    for name, _column_type, _default in reversed(_COLUMNS):
        if name not in existing:
            continue
        with op.batch_alter_table("signals", schema=None) as batch_op:
            batch_op.drop_column(name)
