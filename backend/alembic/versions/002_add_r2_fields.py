"""Add R2 storage fields to resumes table

Revision ID: 002_add_r2_fields
Revises: 001_initial_schema
Create Date: 2024-12-01 15:30:00.000000

The baseline migration already defines these columns for fresh databases.
The helpers only add what is missing, so this revision is also safe for
partially initialized databases and never rewrites existing rows.
"""
from app.database.migration_helpers import add_column_if_missing, drop_column_if_exists

# revision identifiers, used by Alembic.
revision = '002_add_r2_fields'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    add_column_if_missing('resumes', 'r2_key', 'VARCHAR(500)')
    add_column_if_missing('resumes', 'r2_public_url', 'VARCHAR(500)')


def downgrade() -> None:
    drop_column_if_exists('resumes', 'r2_public_url')
    drop_column_if_exists('resumes', 'r2_key')
