"""팀 메모 API 보강 (11/17): '지금 반영' 상태, 동의 안 해서 건너뛴 기록, 채팅에서 고침(CHAT)

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-17 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('team_memories', sa.Column('ai_skipped', postgresql.JSONB(), server_default='[]', nullable=False))
    op.add_column('team_memories', sa.Column('refresh_status', sa.String(length=8), server_default='IDLE', nullable=False))
    op.add_column('team_memories', sa.Column('refresh_started_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('team_memories', sa.Column('refresh_finished_at', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint('ck_team_memories_refresh_status', 'team_memories',
                               "refresh_status IN ('IDLE', 'RUNNING', 'DONE', 'FAILED')")
    op.drop_constraint('ck_memory_revisions_source', 'memory_revisions', type_='check')
    op.create_check_constraint('ck_memory_revisions_source', 'memory_revisions',
                               "source IN ('INIT', 'HUMAN', 'AI', 'REVERT', 'CHAT')")


def downgrade() -> None:
    op.execute("UPDATE memory_revisions SET source = 'AI' WHERE source = 'CHAT'")
    op.drop_constraint('ck_memory_revisions_source', 'memory_revisions', type_='check')
    op.create_check_constraint('ck_memory_revisions_source', 'memory_revisions',
                               "source IN ('INIT', 'HUMAN', 'AI', 'REVERT')")
    op.drop_constraint('ck_team_memories_refresh_status', 'team_memories', type_='check')
    op.drop_column('team_memories', 'refresh_finished_at')
    op.drop_column('team_memories', 'refresh_started_at')
    op.drop_column('team_memories', 'refresh_status')
    op.drop_column('team_memories', 'ai_skipped')
