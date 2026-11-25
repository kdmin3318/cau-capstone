"""알림: 담당 지정·연장 승인 (11/21 동민 노션 'dev 테스트 0.5.0')

- ASSIGNED(남이 나를 담당으로 정함) · ASSIGNEE_REMOVED(담당에서 빠짐) · EXTENSION_APPROVED(연장 요청을 조장이 승인)
- data: 한 번에 여러 작업을 맡으면 알림 하나로 묶으려고 작업 번호 목록 {"task_ids": [...]}

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-21 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0022'
down_revision: str | None = '0021'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("('CHECKIN', 'MISSED', 'LEADER_ALERT', 'HELP_REQUESTED', 'EXTENSION_REQUESTED', 'REASSIGNED', "
       "'REASSIGNED_AWAY', 'UNASSIGNED')")
NEW = ("('CHECKIN', 'MISSED', 'LEADER_ALERT', 'HELP_REQUESTED', 'EXTENSION_REQUESTED', 'REASSIGNED', "
       "'REASSIGNED_AWAY', 'UNASSIGNED', 'ASSIGNED', 'ASSIGNEE_REMOVED', 'EXTENSION_APPROVED')")


def upgrade() -> None:
    op.add_column('notifications', sa.Column('data', postgresql.JSONB(none_as_null=True), nullable=True))
    op.drop_constraint('ck_notifications_type', 'notifications', type_='check')
    op.create_check_constraint('ck_notifications_type', 'notifications', f"type IN {NEW}")


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type IN ('ASSIGNED', 'ASSIGNEE_REMOVED', 'EXTENSION_APPROVED')")
    op.drop_constraint('ck_notifications_type', 'notifications', type_='check')
    op.create_check_constraint('ck_notifications_type', 'notifications', f"type IN {OLD}")
    op.drop_column('notifications', 'data')
