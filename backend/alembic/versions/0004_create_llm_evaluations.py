"""AI 완료 조건 확인 테이블 생성 (DB 설계서 v0.5 3.16, 3.17)

llm_evaluations, llm_evaluation_items

설계서와 다른 점
- 미리 확인(PREVIEW)은 본문 수정 기록 테이블이 아직 없어서 revision_id 대신
  page_version(확인한 본문 버전)과 content_snapshot(본문 사본)을 남김

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-27 11:38:41.761116
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('llm_evaluations',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('purpose', sa.String(length=10), nullable=False),
    sa.Column('submission_id', sa.BigInteger(), nullable=True),
    sa.Column('page_version', sa.Integer(), nullable=True),
    sa.Column('content_snapshot', sa.Text(), nullable=True),
    sa.Column('requested_by', sa.BigInteger(), nullable=True),
    sa.Column('criteria_snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('model', sa.String(length=50), nullable=False),
    sa.Column('prompt_version', sa.String(length=20), nullable=False),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('input_hash', sa.String(length=64), nullable=False),
    sa.Column('pii_redacted', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', sa.String(length=10), server_default='PENDING', nullable=False),
    sa.Column('result', sa.String(length=15), nullable=True),
    sa.Column('attempt_count', sa.SmallInteger(), server_default='0', nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(purpose = 'JUDGE' AND submission_id IS NOT NULL) OR (purpose = 'PREVIEW' AND requested_by IS NOT NULL AND page_version IS NOT NULL)", name='ck_llm_evaluations_target'),
    sa.CheckConstraint("purpose IN ('JUDGE', 'PREVIEW')", name='ck_llm_evaluations_purpose'),
    sa.CheckConstraint("result IS NULL OR result IN ('ALL_MET', 'PARTIAL', 'UNVERIFIABLE')", name='ck_llm_evaluations_result'),
    sa.CheckConstraint("status <> 'DONE' OR result IS NOT NULL", name='ck_llm_evaluations_done_result'),
    sa.CheckConstraint("status IN ('PENDING', 'DONE', 'FAILED', 'SKIPPED')", name='ck_llm_evaluations_status'),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['submission_id'], ['submissions.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_llm_evaluations_input_hash', 'llm_evaluations', ['input_hash'], unique=False)
    op.create_index('ix_llm_evaluations_retry', 'llm_evaluations', ['status'], unique=False, postgresql_where=sa.text("status IN ('PENDING', 'FAILED')"))
    op.create_index('ix_llm_evaluations_task_purpose_time', 'llm_evaluations', ['task_id', 'purpose', sa.literal_column('requested_at DESC')], unique=False)
    op.create_table('llm_evaluation_items',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('evaluation_id', sa.BigInteger(), nullable=False),
    sa.Column('criterion_index', sa.SmallInteger(), nullable=False),
    sa.Column('criterion_text', sa.Text(), nullable=False),
    sa.Column('verdict', sa.String(length=12), nullable=False),
    sa.Column('quote', sa.Text(), nullable=True),
    sa.Column('quote_verified', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('feedback', sa.Text(), nullable=True),
    sa.CheckConstraint("verdict IN ('MET', 'NOT_MET', 'UNDETERMINED')", name='ck_llm_evaluation_items_verdict'),
    sa.ForeignKeyConstraint(['evaluation_id'], ['llm_evaluations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('evaluation_id', 'criterion_index', name='uq_llm_evaluation_items_index')
    )


def downgrade() -> None:
    op.drop_table('llm_evaluation_items')
    op.drop_index('ix_llm_evaluations_task_purpose_time', table_name='llm_evaluations')
    op.drop_index('ix_llm_evaluations_retry', table_name='llm_evaluations', postgresql_where=sa.text("status IN ('PENDING', 'FAILED')"))
    op.drop_index('ix_llm_evaluations_input_hash', table_name='llm_evaluations')
    op.drop_table('llm_evaluations')
