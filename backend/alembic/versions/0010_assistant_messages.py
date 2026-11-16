"""AI 팀원에게 물어보기: 질문·답 기록

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-10 22:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op


revision: str = '0010'
down_revision: str | None = '0009'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'assistant_messages',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('answer', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('status', sa.String(length=8), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=True),
        sa.Column('error', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('DONE', 'FAILED')", name='ck_assistant_messages_status'),
    )
    op.create_index('ix_assistant_messages_user_team_time', 'assistant_messages', ['user_id', 'team_id', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_assistant_messages_user_team_time', table_name='assistant_messages')
    op.drop_table('assistant_messages')
