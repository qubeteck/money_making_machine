"""add daily backtest results and scan metadata

Revision ID: 9f3c1a7b2d40
Revises: c8d2e4f6a1b3
Create Date: 2026-11-30 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9f3c1a7b2d40"
down_revision: Union[str, Sequence[str], None] = "c8d2e4f6a1b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def _column_exists(table: str, column: str) -> bool:
    return column in {
        item["name"] for item in sa.inspect(op.get_bind()).get_columns(table)
    }


def upgrade() -> None:
    """Persist per-pair validation and scan metadata.

    ``create_all`` creates new tables but never alters existing ones.  The
    explicit checks keep this migration safe on databases that were already
    repaired by the runtime ``init_db`` migration.
    """
    if not _table_exists("daily_backtest_results"):
        op.create_table(
            "daily_backtest_results",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("run_id", sa.String(length=40), nullable=False),
            sa.Column("run_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("signature", sa.String(length=40), nullable=False),
            sa.Column("days", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("symbol", sa.String(length=50), nullable=False),
            sa.Column("candles", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("return_pct", sa.Float(), nullable=False, server_default="0"),
            sa.Column("trades", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("win_rate", sa.Float(), nullable=False, server_default="0"),
            sa.Column("profit_factor", sa.Float(), nullable=False, server_default="0"),
            sa.Column("max_drawdown_pct", sa.Float(), nullable=False, server_default="0"),
            sa.Column("data_start", sa.DateTime(timezone=True), nullable=True),
            sa.Column("data_end", sa.DateTime(timezone=True), nullable=True),
            sa.Column("eligible", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("error", sa.Text(), nullable=False, server_default=""),
        )
        op.create_index(
            "ix_daily_backtest_results_run_id",
            "daily_backtest_results",
            ["run_id"],
        )
        op.create_index(
            "ix_daily_backtest_results_run_at",
            "daily_backtest_results",
            ["run_at"],
        )
        op.create_index(
            "ix_daily_backtest_results_signature",
            "daily_backtest_results",
            ["signature"],
        )
        op.create_index(
            "ix_daily_backtest_results_symbol",
            "daily_backtest_results",
            ["symbol"],
        )
        op.create_index(
            "ix_daily_backtest_results_eligible",
            "daily_backtest_results",
            ["eligible"],
        )

    scan_columns = (
        ("strategy", sa.String(length=40), ""),
        ("regime", sa.String(length=30), ""),
        ("confidence", sa.Float(), "0"),
    )
    if _table_exists("scan_results"):
        for name, column_type, default in scan_columns:
            if _column_exists("scan_results", name):
                continue
            with op.batch_alter_table("scan_results", schema=None) as batch_op:
                batch_op.add_column(
                    sa.Column(name, column_type, nullable=False, server_default=default)
                )

    if _table_exists("bot_settings") and not _column_exists(
        "bot_settings", "daily_stop_date"
    ):
        with op.batch_alter_table("bot_settings", schema=None) as batch_op:
            batch_op.add_column(sa.Column("daily_stop_date", sa.String(10), nullable=True))


def downgrade() -> None:
    """Remove the validation table and scan metadata."""
    if _table_exists("bot_settings") and _column_exists("bot_settings", "daily_stop_date"):
        with op.batch_alter_table("bot_settings", schema=None) as batch_op:
            batch_op.drop_column("daily_stop_date")
    if _table_exists("daily_backtest_results"):
        op.drop_table("daily_backtest_results")
    if _table_exists("scan_results"):
        for name in ("confidence", "regime", "strategy"):
            if _column_exists("scan_results", name):
                with op.batch_alter_table("scan_results", schema=None) as batch_op:
                    batch_op.drop_column(name)
