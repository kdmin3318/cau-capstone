"""팀 메모 (AI 팀원의 기억) + 버전 기록

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-12 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0013'
down_revision: str | None = '0012'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'team_memories',
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('updated_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('records_changed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ai_synced_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ai_lines', postgresql.JSONB(), server_default='{}', nullable=False),
        sa.CheckConstraint('char_length(body) <= 10000', name='ck_team_memories_body_length'),
    )
    op.create_table(
        'memory_revisions',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('source', sa.String(length=10), nullable=False),
        sa.Column('edited_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('summary', sa.String(length=300), server_default='', nullable=False),
        sa.Column('record_ids', postgresql.JSONB(), server_default='[]', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('team_id', 'version', name='uq_memory_revisions_team_version'),
        sa.CheckConstraint("source IN ('INIT', 'HUMAN', 'AI', 'REVERT')", name='ck_memory_revisions_source'),
    )


def downgrade() -> None:
    op.drop_table('memory_revisions')
    op.drop_table('team_memories')
