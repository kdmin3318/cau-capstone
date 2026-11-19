"""AI 팀원에게 맡긴 작업 + 결과물(보고서·PPT) (11/17 동민)

- tasks.ai_assignment: AI 팀원이 맡은 작업이면 {formats, instructions, sources}. 사람 담당자는 없음
- ai_deliverables: AI가 만든 결과물 (형식마다 버전이 쌓임)

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-17 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0018'
down_revision: str | None = '0017'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('ai_assignment', postgresql.JSONB(), nullable=True))
    op.create_table(
        'ai_deliverables',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('task_id', sa.BigInteger(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('format', sa.String(length=10), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('content', postgresql.JSONB(), nullable=True),
        sa.Column('source_keys', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('skipped', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('model', sa.String(length=80), nullable=True),
        sa.Column('error', sa.String(length=200), nullable=True),
        sa.Column('created_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("format IN ('REPORT', 'PPT')", name='ck_ai_deliverables_format'),
        sa.CheckConstraint("status IN ('DONE', 'FAILED')", name='ck_ai_deliverables_status'),
    )
    op.create_index('ix_ai_deliverables_task', 'ai_deliverables', ['task_id', 'format', 'version'])
    op.drop_constraint('ck_ai_calls_feature', 'ai_calls', type_='check')
    op.create_check_constraint('ck_ai_calls_feature', 'ai_calls',
                               "feature IN ('ASK', 'PLAN', 'CRITERIA', 'MEMORY', 'JUDGE', 'PREVIEW', 'OUTPUT')")


def downgrade() -> None:
    op.execute("DELETE FROM ai_calls WHERE feature = 'OUTPUT'")
    op.drop_constraint('ck_ai_calls_feature', 'ai_calls', type_='check')
    op.create_check_constraint('ck_ai_calls_feature', 'ai_calls',
                               "feature IN ('ASK', 'PLAN', 'CRITERIA', 'MEMORY', 'JUDGE', 'PREVIEW')")
    op.drop_index('ix_ai_deliverables_task', table_name='ai_deliverables')
    op.drop_table('ai_deliverables')
    op.drop_column('tasks', 'ai_assignment')
