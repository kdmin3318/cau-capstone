"""작업 본문 버전 기록 + 댓글·파일을 지운 사람 (11/17 인준: 최근 활동 상세)

자동 저장이라 저장마다 남기면 너무 많아서, 같은 사람이 10분 안에 이어서 저장하면 한 버전으로 합침.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-17 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'task_page_revisions',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('task_id', sa.BigInteger(), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('page_version', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('previous', sa.Text(), nullable=False, server_default=''),
        sa.Column('summary', sa.String(length=100), nullable=False, server_default=''),
        sa.Column('edited_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('saved_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_task_page_revisions_task_time', 'task_page_revisions', ['task_id', 'saved_at'])
    # 최근 활동 '누가 지웠는지' (예전 것은 비어 있음)
    op.add_column('task_comments', sa.Column('deleted_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
    op.add_column('attachments', sa.Column('deleted_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))


def downgrade() -> None:
    op.drop_column('attachments', 'deleted_by')
    op.drop_column('task_comments', 'deleted_by')
    op.drop_index('ix_task_page_revisions_task_time', table_name='task_page_revisions')
    op.drop_table('task_page_revisions')
