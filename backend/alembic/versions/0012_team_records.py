"""팀 기록 (피드백·회의록·카톡 대화·결정·자료) + 관련 작업

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-12 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = '0012'
down_revision: str | None = '0011'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'team_records',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('title', sa.String(length=100), nullable=False),
        sa.Column('source', sa.String(length=50), nullable=True),
        sa.Column('occurred_on', sa.Date(), nullable=False),
        sa.Column('body', sa.Text(), server_default='', nullable=False),
        sa.Column('version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('created_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('last_edited_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('FEEDBACK', 'MEETING', 'CHAT', 'DECISION', 'MATERIAL')", name='ck_team_records_kind'),
        sa.CheckConstraint('char_length(title) BETWEEN 1 AND 100', name='ck_team_records_title_length'),
        sa.CheckConstraint('char_length(body) <= 20000', name='ck_team_records_body_length'),
    )
    op.create_index('ix_team_records_team_date', 'team_records', ['team_id', 'occurred_on'],
                    postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_table(
        'record_tasks',
        sa.Column('record_id', sa.BigInteger(), sa.ForeignKey('team_records.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('task_id', sa.BigInteger(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), primary_key=True),
    )
    op.create_index('ix_record_tasks_task', 'record_tasks', ['task_id'])


def downgrade() -> None:
    op.drop_index('ix_record_tasks_task', table_name='record_tasks')
    op.drop_table('record_tasks')
    op.drop_index('ix_team_records_team_date', table_name='team_records')
    op.drop_table('team_records')
