"""알림 (중간 점검·미제출·조장 알림·도움/연장 요청·재배정) + 조장 띠 '확인했어요' 기록

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-09 22:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = '0009'
down_revision: str | None = '0008'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TYPES = "('CHECKIN', 'MISSED', 'LEADER_ALERT', 'HELP_REQUESTED', 'EXTENSION_REQUESTED', 'REASSIGNED', 'REASSIGNED_AWAY', 'UNASSIGNED')"


def upgrade() -> None:
    op.create_table(
        'notifications',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('task_id', sa.BigInteger(), sa.ForeignKey('tasks.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('type', sa.String(length=24), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('actor_id', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=True),
        sa.Column('response', sa.String(length=12), nullable=True),
        sa.Column('response_note', sa.String(length=300), nullable=True),
        sa.Column('requested_due_date', sa.Date(), nullable=True),
        sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(f"type IN {TYPES}", name='ck_notifications_type'),
        sa.CheckConstraint(
            "response IS NULL OR response IN ('IN_PROGRESS', 'HELP', 'EXTEND')", name='ck_notifications_response'
        ),
    )
    op.create_index('ix_notifications_user_time', 'notifications', ['user_id', 'created_at'])
    op.create_index(
        'uq_notifications_once', 'notifications', ['task_id', 'user_id', 'type'], unique=True,
        postgresql_where=sa.text("type IN ('CHECKIN', 'MISSED', 'LEADER_ALERT')"),
    )


    op.create_table(
        'attention_dismissals',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('key', sa.String(length=80), nullable=False),
        sa.Column('dismissed_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('team_id', 'key', name='uq_attention_dismissals_team_key'),
    )


def downgrade() -> None:
    op.drop_table('attention_dismissals')
    op.drop_index('uq_notifications_once', table_name='notifications')
    op.drop_index('ix_notifications_user_time', table_name='notifications')
    op.drop_table('notifications')
