"""Add R2 storage fields to resumes table

Revision ID: 002_add_r2_fields
Revises: 001_initial_schema
Create Date: 2024-12-01 15:30:00.000000

The baseline migration (001_initial_schema) already defines these columns for
fresh databases.  ``IF NOT EXISTS`` keeps this revision safe for databases that
were created from the baseline as well as for databases created before the R2
columns were added, without dropping or rewriting any existing data.
"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '002_add_r2_fields'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add R2 fields to resumes table (idempotent for PostgreSQL).
    op.execute("ALTER TABLE resumes ADD COLUMN IF NOT EXISTS r2_key VARCHAR(500)")
    op.execute(
        "ALTER TABLE resumes ADD COLUMN IF NOT EXISTS r2_public_url VARCHAR(500)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE resumes DROP COLUMN IF EXISTS r2_public_url")
    op.execute("ALTER TABLE resumes DROP COLUMN IF EXISTS r2_key")
