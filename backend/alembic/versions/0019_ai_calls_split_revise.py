"""AI 호출 기록: 작업 쪼개기(SPLIT)·계획 수정(REVISE)을 첫 계획(PLAN)과 따로 (11/20 동민 #43 리뷰)

프롬프트도 답 길이도 달라서 ai_usage로 속도·비용을 따로 보려고.
예전 기록은 prompt_version으로 나눠 옮김 (계획 수정은 'rev-'로 시작).

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-20 17:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = '0019'
down_revision: str | None = '0018'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "feature IN ('ASK', 'PLAN', 'CRITERIA', 'MEMORY', 'JUDGE', 'PREVIEW', 'OUTPUT')"
NEW = "feature IN ('ASK', 'PLAN', 'SPLIT', 'REVISE', 'CRITERIA', 'MEMORY', 'JUDGE', 'PREVIEW', 'OUTPUT')"


def upgrade() -> None:
    op.drop_constraint('ck_ai_calls_feature', 'ai_calls', type_='check')
    op.create_check_constraint('ck_ai_calls_feature', 'ai_calls', NEW)
    op.execute("UPDATE ai_calls SET feature = 'REVISE', prompt_version = substr(prompt_version, 5) "
               "WHERE feature = 'PLAN' AND prompt_version LIKE 'rev-%'")


def downgrade() -> None:
    op.execute("UPDATE ai_calls SET feature = 'PLAN', prompt_version = 'rev-' || prompt_version WHERE feature = 'REVISE'")
    op.execute("UPDATE ai_calls SET feature = 'PLAN' WHERE feature = 'SPLIT'")
    op.drop_constraint('ck_ai_calls_feature', 'ai_calls', type_='check')
    op.create_check_constraint('ck_ai_calls_feature', 'ai_calls', OLD)
