"""첨부 파일에서 뽑아낸 글 저장 (attachments.extracted_text, extract_status)

PPT·Word·PDF 내용을 AI 완료 조건 확인에 쓰기 위해 추가 (설계서 v0.5에 없음, v0.6에 반영 예정)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-03 12:54:34.509898
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = '0006'
down_revision: str | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('attachments', sa.Column('extracted_text', sa.Text(), nullable=True))
    op.add_column('attachments', sa.Column('extract_status', sa.String(length=12), nullable=True))
    op.create_check_constraint(
        'ck_attachments_extract_status',
        'attachments',
        "extract_status IS NULL OR extract_status IN ('READABLE', 'UNREADABLE', 'FAILED')",
    )


def downgrade() -> None:
    op.drop_constraint('ck_attachments_extract_status', 'attachments', type_='check')
    op.drop_column('attachments', 'extract_status')
    op.drop_column('attachments', 'extracted_text')
