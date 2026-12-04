"""완료 조건 체크를 서버에 저장 (12/2 동민·인준)

- tasks.criteria_checks: 사람이 직접 체크하거나 푼 것만 {"0": {"text": 조건 문구, "checked": true, "by": user_id, "at": ISO 시각}}
- AI 확인에서 충족(MET)인 조건은 따로 저장하지 않고 화면에 줄 때 체크로 합침. 사람이 고친 게 있으면 사람 쪽이 이김
- 조건 문구가 바뀌면 그 번호의 체크는 무시 (문구까지 같아야 적용)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-04 11:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0023'
down_revision: str | None = '0022'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('tasks', sa.Column('criteria_checks', postgresql.JSONB(), nullable=False,
                                     server_default=sa.text("'{}'::jsonb")))


def downgrade() -> None:
    op.drop_column('tasks', 'criteria_checks')
