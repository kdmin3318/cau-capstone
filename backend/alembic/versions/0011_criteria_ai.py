"""완료 조건 'AI 팀원에게 받기' (#28)

#23의 0010을 이미 올린 DB에도 들어가게 따로 뺀 마이그레이션 (동민 #28 리뷰).
- assistant_messages.kind: ASK(질문) / CRITERIA(완료 조건 받기) → 하루 횟수를 따로 셈
(1분 주기 자동 채우기와 CRITERIA_FILLED 알림은 11/15 회의에서 뺌)

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-15 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '0011'
down_revision: str | None = '0010'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('assistant_messages', sa.Column('kind', sa.String(length=10), server_default='ASK', nullable=False))
    op.create_check_constraint('ck_assistant_messages_kind', 'assistant_messages', "kind IN ('ASK', 'CRITERIA')")


def downgrade() -> None:
    op.execute("DELETE FROM assistant_messages WHERE kind = 'CRITERIA'")
    op.drop_constraint('ck_assistant_messages_kind', 'assistant_messages', type_='check')
    op.drop_column('assistant_messages', 'kind')
