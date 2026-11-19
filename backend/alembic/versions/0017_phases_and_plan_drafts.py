"""큰 단계 + 계획 초안 저장 (11/16 회의, 11/17 인준)

- project_phases: 이름·설명·시작일·종료일·순서. 작업이 없는 단계도 저장 (daily는 나중 단계를 큰 단계로만 둠)
- tasks.phase_id: 작업이 속한 단계 (단계를 지우면 작업은 남고 단계만 빠짐)
- plan_drafts: 계획 초안을 서버에 저장 (새로고침해도 이어서 고치기). 반영하면 APPLIED → 두 번 반영 못 함

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-17 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0017'
down_revision: str | None = '0016'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'project_phases',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(length=80), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=False, server_default=''),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('end_date >= start_date', name='ck_project_phases_dates'),
    )
    op.create_index('ix_project_phases_team', 'project_phases', ['team_id', 'position'],
                    postgresql_where=sa.text('deleted_at IS NULL'))
    op.add_column('tasks', sa.Column('phase_id', sa.BigInteger(),
                                     sa.ForeignKey('project_phases.id', ondelete='SET NULL'), nullable=True))
    op.create_index('ix_tasks_phase', 'tasks', ['phase_id'], postgresql_where=sa.text('phase_id IS NOT NULL'))

    op.create_table(
        'plan_drafts',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column('team_id', sa.BigInteger(), sa.ForeignKey('teams.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False, server_default='INITIAL'),
        sa.Column('data', postgresql.JSONB(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('status', sa.String(length=10), nullable=False, server_default='OPEN'),
        sa.Column('created_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('updated_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('applied_by', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('applied_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('OPEN', 'APPLIED', 'DISCARDED')", name='ck_plan_drafts_status'),
        sa.CheckConstraint("kind IN ('INITIAL', 'REVISION')", name='ck_plan_drafts_kind'),
    )
    # 팀마다 종류별로 열린 초안은 하나 (새로 받으면 앞 초안은 DISCARDED)
    op.create_index('uq_plan_drafts_open', 'plan_drafts', ['team_id', 'kind'], unique=True,
                    postgresql_where=sa.text("status = 'OPEN'"))


def downgrade() -> None:
    op.drop_index('uq_plan_drafts_open', table_name='plan_drafts')
    op.drop_table('plan_drafts')
    op.drop_index('ix_tasks_phase', table_name='tasks')
    op.drop_column('tasks', 'phase_id')
    op.drop_index('ix_project_phases_team', table_name='project_phases')
    op.drop_table('project_phases')
