"""탈퇴한 회원이 같은 이메일로 다시 가입할 수 있게 (10/12 회의)

이메일 중복 검사 인덱스를 탈퇴하지 않은 회원(deleted_at IS NULL)에만 걸리도록 바꿉니다.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("uq_users_email_lower", table_name="users")
    op.create_index(
        "uq_users_email_lower_active",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_users_email_lower_active", table_name="users")
    # 되돌릴 때 탈퇴 회원과 같은 이메일이 이미 있으면 실패합니다. 그 경우 중복을 먼저 정리해야 해요.
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
