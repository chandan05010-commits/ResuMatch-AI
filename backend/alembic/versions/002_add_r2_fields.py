"""Add R2 storage fields to resumes table

Revision ID: 002_add_r2_fields
Revises: 001_initial_schema
Create Date: 2024-12-01 15:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '002_add_r2_fields'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add R2 fields to resumes table
    op.add_column('resumes', sa.Column('r2_key', sa.String(500), nullable=True))
    op.add_column('resumes', sa.Column('r2_public_url', sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column('resumes', 'r2_public_url')
    op.drop_column('resumes', 'r2_key')