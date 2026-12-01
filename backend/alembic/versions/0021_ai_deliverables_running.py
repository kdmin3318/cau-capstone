"""AI 팀원 결과물을 뒤에서 만들기 (11/20 동민 #46: 오래 걸리니 기다리는 동안 다른 일 하게)

status에 RUNNING(만드는 중), 끝난 시각 finished_at.

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-20 18:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('ai_deliverables', sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint('ck_ai_deliverables_status', 'ai_deliverables', type_='check')
    op.create_check_constraint('ck_ai_deliverables_status', 'ai_deliverables', "status IN ('RUNNING', 'DONE', 'FAILED')")


def downgrade() -> None:
    op.execute("UPDATE ai_deliverables SET status = 'FAILED', error = '중단됨' WHERE status = 'RUNNING'")
    op.drop_constraint('ck_ai_deliverables_status', 'ai_deliverables', type_='check')
    op.create_check_constraint('ck_ai_deliverables_status', 'ai_deliverables', "status IN ('DONE', 'FAILED')")
    op.drop_column('ai_deliverables', 'finished_at')
