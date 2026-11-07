"""첨부 파일 글을 못 뽑은 이유 저장 (attachments.extract_note)

PR #11 리뷰: 화면에 "읽지 못했어요" 같은 일반 문구 대신 구체적인 이유를 보여 주려고 추가

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-07 09:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = '0007'
down_revision: str | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('attachments', sa.Column('extract_note', sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column('attachments', 'extract_note')
