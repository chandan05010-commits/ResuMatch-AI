"""Ensure scan columns match the ORM models

Revision ID: 004_ensure_scan_columns
Revises: 003_align_auth_columns
Create Date: 2024-12-02 10:00:00.000000

``job_description_text`` exists in the baseline schema and the ORM model, but
databases created by an older ``create_all`` run may not have it.  Add it only
when missing so existing scans and resumes are untouched.
"""
from app.database.migration_helpers import add_column_if_missing, drop_column_if_exists

# revision identifiers, used by Alembic.
revision = '004_ensure_scan_columns'
down_revision = '003_align_auth_columns'
branch_labels = None
depends_on = None


def upgrade() -> None:
    add_column_if_missing('resume_scans', 'job_description_text', 'TEXT')


def downgrade() -> None:
    drop_column_if_exists('resume_scans', 'job_description_text')
