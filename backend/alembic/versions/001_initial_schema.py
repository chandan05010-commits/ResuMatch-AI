"""Initial schema

Revision ID: 001_initial_schema
Revises:
Create Date: 2024-12-01 15:00:00.000000

This migration is idempotent so it can also finish a database that was
partially initialized by an earlier ``create_all`` run or an interrupted
deploy.  Existing tables, rows and indexes are never dropped.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from app.database.migration_helpers import create_index_if_missing, table_exists

# revision identifiers, used by Alembic.
revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def _create_table(table_name: str, *columns, **kwargs) -> None:
    """Create a table only when it is missing."""
    if not table_exists(table_name):
        op.create_table(table_name, *columns, **kwargs)


def upgrade() -> None:
    # Create users table
    _create_table(
        'users',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('email', sa.String(255), unique=True, nullable=False),
        sa.Column('hashed_password', sa.String(255), nullable=False),
        sa.Column('full_name', sa.String(255), nullable=False),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('is_verified', sa.Boolean, default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    create_index_if_missing('ix_users_email', 'users', ['email'], unique=True)

    # Create refresh_tokens table
    _create_table(
        'refresh_tokens',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked', sa.Boolean, default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    create_index_if_missing('ix_refresh_tokens_user_id', 'refresh_tokens', ['user_id'])
    create_index_if_missing('ix_refresh_tokens_token_hash', 'refresh_tokens', ['token_hash'], unique=True)

    # Create password_reset_otps table
    _create_table(
        'password_reset_otps',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('otp_hash', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('attempts', sa.Integer, default=0),
        sa.Column('max_attempts', sa.Integer, default=5),
        sa.Column('used', sa.Boolean, default=False),
        sa.Column('verified', sa.Boolean, default=False),
        sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    create_index_if_missing('ix_password_reset_otps_user_id', 'password_reset_otps', ['user_id'])

    # Create resumes table
    _create_table(
        'resumes',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('file_size', sa.Integer, nullable=False),
        sa.Column('content_type', sa.String(100), nullable=False),
        sa.Column('storage_path', sa.String(500), nullable=False),
        sa.Column('r2_key', sa.String(500), nullable=True),
        sa.Column('r2_public_url', sa.String(500), nullable=True),
        sa.Column('extracted_text', sa.Text, nullable=True),
        sa.Column('extraction_metadata', sa.JSON, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    create_index_if_missing('ix_resumes_user_id', 'resumes', ['user_id'])

    # Create job_descriptions table
    _create_table(
        'job_descriptions',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('company', sa.String(255), nullable=True),
        sa.Column('description', sa.Text, nullable=False),
        sa.Column('url', sa.String(500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    create_index_if_missing('ix_job_descriptions_user_id', 'job_descriptions', ['user_id'])

    # Create resume_scans table
    _create_table(
        'resume_scans',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('resume_id', UUID(as_uuid=True), sa.ForeignKey('resumes.id', ondelete='CASCADE'), nullable=False),
        sa.Column('job_description_id', UUID(as_uuid=True), sa.ForeignKey('job_descriptions.id', ondelete='SET NULL'), nullable=True),
        sa.Column('target_job_title', sa.String(255), nullable=False),
        sa.Column('job_description_text', sa.Text, nullable=True),
        sa.Column('ats_score', sa.Integer, nullable=True),
        sa.Column('status', sa.String(20), nullable=False, default='pending'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    )
    create_index_if_missing('ix_resume_scans_user_id', 'resume_scans', ['user_id'])
    create_index_if_missing('ix_resume_scans_resume_id', 'resume_scans', ['resume_id'])

    # Create analysis_results table
    _create_table(
        'analysis_results',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('scan_id', UUID(as_uuid=True), sa.ForeignKey('resume_scans.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('overall_score', sa.Integer, nullable=False),
        sa.Column('category_scores', sa.JSON, nullable=False),
        sa.Column('keyword_analysis', sa.JSON, nullable=False),
        sa.Column('skill_analysis', sa.JSON, nullable=False),
        sa.Column('wording_analysis', sa.JSON, nullable=False),
        sa.Column('action_verb_analysis', sa.JSON, nullable=False),
        sa.Column('metrics_analysis', sa.JSON, nullable=False),
        sa.Column('formatting_analysis', sa.JSON, nullable=False),
        sa.Column('section_analysis', sa.JSON, nullable=False),
        sa.Column('bullet_analysis', sa.JSON, nullable=False),
        sa.Column('job_match', sa.JSON, nullable=False),
        sa.Column('improvement_plan', sa.JSON, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # Create applications table
    _create_table(
        'applications',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('company', sa.String(255), nullable=False),
        sa.Column('job_title', sa.String(255), nullable=False),
        sa.Column('application_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('job_url', sa.String(500), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, default='saved'),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    create_index_if_missing('ix_applications_user_id', 'applications', ['user_id'])
    create_index_if_missing('ix_applications_status', 'applications', ['status'])


def downgrade() -> None:
    op.drop_table('applications')
    op.drop_table('analysis_results')
    op.drop_table('resume_scans')
    op.drop_table('job_descriptions')
    op.drop_table('resumes')
    op.drop_table('password_reset_otps')
    op.drop_table('refresh_tokens')
    op.drop_table('users')
