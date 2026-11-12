"""AI 팀원에게 물어보기·완료 조건 추천: 질문·답 기록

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

TYPES_OLD = (
    "('CHECKIN', 'MISSED', 'LEADER_ALERT', 'HELP_REQUESTED', 'EXTENSION_REQUESTED', "
    "'REASSIGNED', 'REASSIGNED_AWAY', 'UNASSIGNED')"
)
TYPES_NEW = TYPES_OLD[:-1] + ", 'CRITERIA_FILLED')"


def upgrade() -> None:
    op.create_table(
        'assistant_messages',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('kind', sa.String(length=10), server_default='ASK', nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('answer', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('status', sa.String(length=8), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=True),
        sa.Column('error', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('DONE', 'FAILED')", name='ck_assistant_messages_status'),
        sa.CheckConstraint("kind IN ('ASK', 'CRITERIA')", name='ck_assistant_messages_kind'),
    )
    op.create_index('ix_assistant_messages_user_team_time', 'assistant_messages', ['user_id', 'team_id', 'created_at'])
    # 알림 종류에 CRITERIA_FILLED 추가 (AI 팀원이 빈 완료 조건을 채움)
    op.drop_constraint('ck_notifications_type', 'notifications', type_='check')
    op.create_check_constraint('ck_notifications_type', 'notifications', f"type IN {TYPES_NEW}")


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'CRITERIA_FILLED'")
    op.drop_constraint('ck_notifications_type', 'notifications', type_='check')
    op.create_check_constraint('ck_notifications_type', 'notifications', f"type IN {TYPES_OLD}")
    op.drop_index('ix_assistant_messages_user_team_time', table_name='assistant_messages')
    op.drop_table('assistant_messages')
