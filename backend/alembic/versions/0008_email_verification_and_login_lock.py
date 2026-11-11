"""이메일 인증 + 로그인 실패 제한 + 프로필 칸

- users.email_verified_at, failed_login_count, locked_until
- email_verification_codes
- users.contact_hours(연락 가능 시간), bio(한 줄 소개): 프로필 화면의 가짜 값을 실제 값으로
- 이미 가입한 회원(지금까지 팀이 쓰던 계정)은 인증된 것으로 채움: 배포 직후 갑자기 막히지 않게

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-08 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('users', sa.Column('email_verified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('failed_login_count', sa.Integer(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET email_verified_at = created_at")
    op.add_column('users', sa.Column('contact_hours', sa.String(length=50), nullable=True))
    op.add_column('users', sa.Column('bio', sa.String(length=200), nullable=True))

    op.create_table(
        'email_verification_codes',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('code_hash', sa.String(length=64), nullable=False),
        sa.Column('attempts', sa.SmallInteger(), server_default='0', nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_email_verification_codes_user_id', 'email_verification_codes', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_email_verification_codes_user_id', table_name='email_verification_codes')
    op.drop_table('email_verification_codes')
    op.drop_column('users', 'bio')
    op.drop_column('users', 'contact_hours')
    op.drop_column('users', 'locked_until')
    op.drop_column('users', 'failed_login_count')
    op.drop_column('users', 'email_verified_at')
