"""Align refresh_tokens columns with the ORM models

Revision ID: 003_align_auth_columns
Revises: 002_add_r2_fields
Create Date: 2024-12-01 16:00:00.000000

The ORM model defines ``revoked_at``, ``user_agent`` and ``ip_address`` on
``refresh_tokens`` and the auth layer queries ``revoked_at``.  The baseline
migration predates those columns, so add them when they are missing.  The
statements are idempotent and never touch existing rows.
"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '003_align_auth_columns'
down_revision = '002_add_r2_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE refresh_tokens "
        "ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMP WITH TIME ZONE"
    )
    op.execute(
        "ALTER TABLE refresh_tokens "
        "ADD COLUMN IF NOT EXISTS user_agent VARCHAR(500)"
    )
    op.execute(
        "ALTER TABLE refresh_tokens "
        "ADD COLUMN IF NOT EXISTS ip_address VARCHAR(45)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE refresh_tokens DROP COLUMN IF EXISTS ip_address")
    op.execute("ALTER TABLE refresh_tokens DROP COLUMN IF EXISTS user_agent")
    op.execute("ALTER TABLE refresh_tokens DROP COLUMN IF EXISTS revoked_at")
