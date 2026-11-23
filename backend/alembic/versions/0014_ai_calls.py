"""AI 호출 기록 (속도·실패·토큰·비용·프롬프트 버전)

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-17 13:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = '0014'
down_revision: str | None = '0013'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'ai_calls',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('feature', sa.String(length=10), nullable=False),
        sa.Column('team_id', sa.BigInteger(), nullable=True),
        sa.Column('user_id', sa.BigInteger(), nullable=True),
        sa.Column('provider', sa.String(length=20), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=False),
        sa.Column('prompt_version', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=8), nullable=False),
        sa.Column('error_kind', sa.String(length=20), nullable=True),
        sa.Column('error', sa.String(length=200), nullable=True),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('attempts', sa.SmallInteger(), server_default='1', nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.Column('thinking_tokens', sa.Integer(), nullable=True),
        sa.Column('cost_usd', sa.Numeric(12, 6), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('OK', 'FAILED')", name='ck_ai_calls_status'),
        sa.CheckConstraint("feature IN ('ASK', 'PLAN', 'CRITERIA', 'MEMORY', 'JUDGE', 'PREVIEW')", name='ck_ai_calls_feature'),
    )
    op.create_index('ix_ai_calls_feature_time', 'ai_calls', ['feature', 'created_at'])
    op.create_index('ix_ai_calls_team_time', 'ai_calls', ['team_id', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_ai_calls_team_time', table_name='ai_calls')
    op.drop_index('ix_ai_calls_feature_time', table_name='ai_calls')
    op.drop_table('ai_calls')
