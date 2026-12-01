"""Align refresh_tokens columns with the ORM models

Revision ID: 003_align_auth_columns
Revises: 002_add_r2_fields
Create Date: 2024-12-01 16:00:00.000000

The ORM model defines ``revoked_at``, ``user_agent`` and ``ip_address`` on
``refresh_tokens`` and the auth layer queries ``revoked_at``.  The baseline
migration predates those columns, so add them when they are missing.
"""
from app.database.migration_helpers import add_column_if_missing, drop_column_if_exists

# revision identifiers, used by Alembic.
revision = '003_align_auth_columns'
down_revision = '002_add_r2_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    add_column_if_missing('refresh_tokens', 'revoked_at', 'TIMESTAMP WITH TIME ZONE')
    add_column_if_missing('refresh_tokens', 'user_agent', 'VARCHAR(500)')
    add_column_if_missing('refresh_tokens', 'ip_address', 'VARCHAR(45)')


def downgrade() -> None:
    drop_column_if_exists('refresh_tokens', 'ip_address')
    drop_column_if_exists('refresh_tokens', 'user_agent')
    drop_column_if_exists('refresh_tokens', 'revoked_at')
