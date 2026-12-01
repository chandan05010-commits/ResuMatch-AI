"""Helpers for writing idempotent, cross-dialect Alembic migrations.

The production database may already contain tables, columns or indexes created
by an earlier ``create_all`` run or by an interrupted migration.  These helpers
only add what is missing and never drop or rewrite existing user data.
"""
import sqlalchemy as sa
from alembic import context, op


def is_offline() -> bool:
    """True when Alembic is generating SQL instead of executing it."""
    return context.is_offline_mode()


def table_exists(table_name: str) -> bool:
    """Return True when the table is already present in the target database."""
    if is_offline():
        return False
    return sa.inspect(op.get_bind()).has_table(table_name)


def column_exists(table_name: str, column_name: str) -> bool:
    """Return True when the column is already present in the target table."""
    if is_offline():
        return False
    inspector = sa.inspect(op.get_bind())
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def create_index_if_missing(
    index_name: str,
    table_name: str,
    columns: list[str],
    unique: bool = False,
) -> None:
    """Create an index only when it does not exist.

    ``CREATE INDEX IF NOT EXISTS`` is supported by PostgreSQL and SQLite and is
    also emitted correctly in Alembic offline (``--sql``) mode.
    """
    unique_sql = "UNIQUE " if unique else ""
    column_sql = ", ".join(f'"{column}"' for column in columns)
    op.execute(
        f'CREATE {unique_sql}INDEX IF NOT EXISTS "{index_name}" '
        f'ON "{table_name}" ({column_sql})'
    )


def add_column_if_missing(
    table_name: str,
    column_name: str,
    type_sql: str,
) -> None:
    """Add a column only when it is missing, preserving existing rows."""
    if is_offline():
        op.execute(
            f'ALTER TABLE "{table_name}" ADD COLUMN IF NOT EXISTS '
            f'"{column_name}" {type_sql}'
        )
        return

    if not column_exists(table_name, column_name):
        op.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {type_sql}')


def drop_column_if_exists(table_name: str, column_name: str) -> None:
    """Drop a column only when it exists (used by migration downgrades)."""
    if is_offline():
        op.execute(
            f'ALTER TABLE "{table_name}" DROP COLUMN IF EXISTS "{column_name}"'
        )
        return

    if column_exists(table_name, column_name):
        op.execute(f'ALTER TABLE "{table_name}" DROP COLUMN "{column_name}"')
