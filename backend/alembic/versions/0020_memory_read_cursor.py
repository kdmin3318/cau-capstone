"""AI 팀원 기억: 긴 기록을 나눠 읽는 위치 (11/20 동민 #41 리뷰) + 계획 전에 읽은 채팅 위치 (#45)

예전에는 기록 하나가 3,000자를 넘으면 뒤쪽 3,000자만 읽어서 긴 회의록·카톡의 앞부분이 빠졌음.
이제 16,000자 안이면 통째로, 그보다 길면 나눠서 다음 묶음에 이어 읽음. 어디까지 읽었는지를 ai_cursor에.
계획을 만들기 전에 기억에 안 들어간 채팅을 읽고, 어디까지 읽었는지를 chat_synced_at에.

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-20 17:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0020'
down_revision: str | None = '0019'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('team_memories', sa.Column('ai_cursor', postgresql.JSONB(none_as_null=True), nullable=True))
    op.add_column('team_memories', sa.Column('chat_synced_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('team_memories', 'chat_synced_at')
    op.drop_column('team_memories', 'ai_cursor')
