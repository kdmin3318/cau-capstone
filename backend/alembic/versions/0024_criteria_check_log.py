"""완료 조건 직접 체크를 활동 기록에 남김 (12/4 동민: 직접 체크로 완료된 걸 조장이 볼 수 있게)

task_edit_logs.field에 CRITERIA_CHECK 추가. old/new_value = {index, criterion, checked, source}

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-04 15:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0024'
down_revision: str | None = '0023'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "('TITLE', 'DESCRIPTION', 'ASSIGNEES', 'START_DATE', 'DUE_AT', 'DELIVERABLE_TYPE', 'COMPLETION_CRITERIA', 'DELETED')"
NEW = OLD[:-1] + ", 'CRITERIA_CHECK')"


def upgrade() -> None:
    op.drop_constraint('ck_task_edit_logs_field', 'task_edit_logs', type_='check')
    op.create_check_constraint('ck_task_edit_logs_field', 'task_edit_logs', f"field IN {NEW}")


def downgrade() -> None:
    op.execute("DELETE FROM task_edit_logs WHERE field = 'CRITERIA_CHECK'")
    op.drop_constraint('ck_task_edit_logs_field', 'task_edit_logs', type_='check')
    op.create_check_constraint('ck_task_edit_logs_field', 'task_edit_logs', f"field IN {OLD}")
