"""프로젝트·작업 테이블 생성 (DB 설계서 v0.5 기준 + 10/12 회의 변경)

teams, team_members, tasks, task_assignees, task_pages, attachments,
submissions, task_status_logs, task_flags, task_edit_logs

설계서와 다른 점
- 수락 대기를 하지 않기로 해서 tasks.plan_status, task_assignees의 PENDING·accepted_at 없음
- task_pages.content는 마크다운 텍스트 (JSON 아님)
- teams.rules_text, team_members.rules_agreed_at은 P0-b 전까지 비어 있어도 됨
- teams.name 60자, description 300자, invite_code 8자리

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('teams',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=True),
    sa.Column('invite_code', sa.String(length=8), nullable=False),
    sa.Column('invite_expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('rules_text', sa.Text(), nullable=True),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('invite_code')
    )
    op.create_table('tasks',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('team_id', sa.BigInteger(), nullable=False),
    sa.Column('title', sa.String(length=100), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('deliverable_type', sa.String(length=10), server_default='TEXT', nullable=False),
    sa.Column('completion_criteria', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='NOT_STARTED', nullable=False),
    sa.Column('last_submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('judged_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(due_at AT TIME ZONE 'Asia/Seoul')::date >= start_date", name='ck_tasks_due_after_start'),
    sa.CheckConstraint("deliverable_type IN ('TEXT', 'FILE', 'LINK', 'PHOTO')", name='ck_tasks_deliverable_type'),
    sa.CheckConstraint("jsonb_typeof(completion_criteria) = 'array'", name='ck_tasks_criteria_array'),
    sa.CheckConstraint("status IN ('NOT_STARTED', 'DRAFTING', 'NEEDS_REVISION', 'COMPLETED', 'SUBMITTED', 'SUBMITTED_PARTIAL', 'MISSED')", name='ck_tasks_status'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_tasks_pending_judgment', 'tasks', ['due_at'], unique=False, postgresql_where=sa.text('judged_at IS NULL AND deleted_at IS NULL'))
    op.create_index('ix_tasks_team_due', 'tasks', ['team_id', 'due_at'], unique=False, postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_table('team_members',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('team_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('role', sa.String(length=10), server_default='MEMBER', nullable=False),
    sa.Column('rules_agreed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('joined_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('left_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("role IN ('LEADER', 'MEMBER')", name='ck_team_members_role'),
    sa.ForeignKeyConstraint(['team_id'], ['teams.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('team_id', 'user_id', name='uq_team_members_team_user')
    )
    op.create_index(op.f('ix_team_members_user_id'), 'team_members', ['user_id'], unique=False)
    op.create_index('uq_team_members_one_leader', 'team_members', ['team_id'], unique=True, postgresql_where=sa.text("role = 'LEADER' AND left_at IS NULL"))
    op.create_table('attachments',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('uploader_id', sa.BigInteger(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('original_name', sa.String(length=255), nullable=True),
    sa.Column('storage_key', sa.String(length=500), nullable=True),
    sa.Column('mime_type', sa.String(length=100), nullable=True),
    sa.Column('size_bytes', sa.BigInteger(), nullable=True),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(kind = 'FILE' AND storage_key IS NOT NULL) OR (kind = 'LINK' AND url IS NOT NULL)", name='ck_attachments_kind_fields'),
    sa.CheckConstraint("kind IN ('FILE', 'LINK')", name='ck_attachments_kind'),
    sa.CheckConstraint('size_bytes IS NULL OR size_bytes >= 0', name='ck_attachments_size'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['uploader_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_attachments_task_active', 'attachments', ['task_id'], unique=False, postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_table('submissions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('submitted_by', sa.BigInteger(), nullable=True),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('page_version', sa.Integer(), nullable=False),
    sa.Column('content_snapshot', sa.Text(), nullable=False),
    sa.Column('attachment_ids', postgresql.ARRAY(sa.BigInteger()), server_default=sa.text("'{}'"), nullable=False),
    sa.Column('is_late', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind = 'AUTO' OR submitted_by IS NOT NULL", name='ck_submissions_submitter'),
    sa.CheckConstraint("kind IN ('MANUAL', 'AUTO', 'AS_IS')", name='ck_submissions_kind'),
    sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_submissions_task_time', 'submissions', ['task_id', sa.literal_column('submitted_at DESC')], unique=False)
    op.create_table('task_assignees',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('team_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=10), server_default='ACTIVE', nullable=False),
    sa.Column('assigned_by', sa.BigInteger(), nullable=False),
    sa.Column('start_reason', sa.String(length=15), server_default='INITIAL', nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('end_reason', sa.String(length=15), nullable=True),
    sa.Column('self_approved', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.CheckConstraint("(ended_at IS NULL) = (end_reason IS NULL) AND (status = 'ENDED') = (ended_at IS NOT NULL)", name='ck_task_assignees_ended'),
    sa.CheckConstraint("end_reason IS NULL OR end_reason IN ('SELF_LEFT', 'REMOVED', 'REASSIGNED', 'MEMBER_LEFT')", name='ck_task_assignees_end_reason'),
    sa.CheckConstraint("start_reason IN ('INITIAL', 'ADDED', 'REASSIGNED')", name='ck_task_assignees_start_reason'),
    sa.CheckConstraint("status IN ('ACTIVE', 'ENDED')", name='ck_task_assignees_status'),
    sa.ForeignKeyConstraint(['assigned_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['team_id', 'user_id'], ['team_members.team_id', 'team_members.user_id'], name='fk_task_assignees_team_member', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_task_assignees_active_user', 'task_assignees', ['user_id'], unique=False, postgresql_where=sa.text("status = 'ACTIVE'"))
    op.create_index('uq_task_assignees_current', 'task_assignees', ['task_id', 'user_id'], unique=True, postgresql_where=sa.text('ended_at IS NULL'))
    op.create_table('task_edit_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('field', sa.String(length=30), nullable=False),
    sa.Column('old_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('new_value', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('edited_by', sa.BigInteger(), nullable=False),
    sa.Column('self_approved', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("field IN ('TITLE', 'DESCRIPTION', 'ASSIGNEES', 'START_DATE', 'DUE_AT', 'DELIVERABLE_TYPE', 'COMPLETION_CRITERIA', 'DELETED')", name='ck_task_edit_logs_field'),
    sa.ForeignKeyConstraint(['edited_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_task_edit_logs_task_time', 'task_edit_logs', ['task_id', 'created_at'], unique=False)
    op.create_table('task_flags',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('source_id', sa.BigInteger(), nullable=True),
    sa.Column('created_by', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('cleared_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cleared_by', sa.BigInteger(), nullable=True),
    sa.Column('clear_reason', sa.String(length=20), nullable=True),
    sa.CheckConstraint("clear_reason IS NULL OR clear_reason IN ('RESPONDED', 'SUBMITTED', 'REASSIGNED', 'SELF_CLEARED', 'REJUDGED', 'DISMISSED', 'LEFT_TASK')", name='ck_task_flags_clear_reason'),
    sa.CheckConstraint("type IN ('LATE', 'NO_RESPONSE', 'HELP_REQUESTED', 'OBJECTED', 'COVERED', 'REASSIGNED')", name='ck_task_flags_type'),
    sa.CheckConstraint("type NOT IN ('LATE', 'COVERED', 'REASSIGNED') OR cleared_at IS NULL", name='ck_task_flags_permanent'),
    sa.ForeignKeyConstraint(['cleared_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('uq_task_flags_active', 'task_flags', ['task_id', 'type', sa.literal_column('COALESCE(user_id, 0)')], unique=True, postgresql_where=sa.text('cleared_at IS NULL'))
    op.create_table('task_pages',
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('content', sa.Text(), server_default='', nullable=False),
    sa.Column('version', sa.Integer(), server_default='0', nullable=False),
    sa.Column('last_saved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_edited_by', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['last_edited_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('task_id')
    )
    op.create_table('task_status_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('task_id', sa.BigInteger(), nullable=False),
    sa.Column('from_status', sa.String(length=20), nullable=True),
    sa.Column('to_status', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.String(length=30), nullable=False),
    sa.Column('submission_id', sa.BigInteger(), nullable=True),
    sa.Column('changed_by', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("reason IN ('CREATED', 'DRAFT_SAVED', 'EDIT_STARTED', 'SUBMITTED', 'AUTO_SUBMITTED', 'SUBMITTED_AS_IS', 'LLM_JUDGED', 'LLM_RECHECKED', 'DEADLINE_PASSED', 'DUE_CHANGED', 'REASSIGNED', 'CRITERIA_CHANGED', 'OBJECTION_REJUDGED', 'MANUAL_CORRECTION')", name='ck_task_status_logs_reason'),
    sa.ForeignKeyConstraint(['changed_by'], ['users.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['submission_id'], ['submissions.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_task_status_logs_task_time', 'task_status_logs', ['task_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_task_status_logs_task_time', table_name='task_status_logs')
    op.drop_table('task_status_logs')
    op.drop_table('task_pages')
    op.drop_index('uq_task_flags_active', table_name='task_flags', postgresql_where=sa.text('cleared_at IS NULL'))
    op.drop_table('task_flags')
    op.drop_index('ix_task_edit_logs_task_time', table_name='task_edit_logs')
    op.drop_table('task_edit_logs')
    op.drop_index('uq_task_assignees_current', table_name='task_assignees', postgresql_where=sa.text('ended_at IS NULL'))
    op.drop_index('ix_task_assignees_active_user', table_name='task_assignees', postgresql_where=sa.text("status = 'ACTIVE'"))
    op.drop_table('task_assignees')
    op.drop_index('ix_submissions_task_time', table_name='submissions')
    op.drop_table('submissions')
    op.drop_index('ix_attachments_task_active', table_name='attachments', postgresql_where=sa.text('deleted_at IS NULL'))
    op.drop_table('attachments')
    op.drop_index('uq_team_members_one_leader', table_name='team_members', postgresql_where=sa.text("role = 'LEADER' AND left_at IS NULL"))
    op.drop_index(op.f('ix_team_members_user_id'), table_name='team_members')
    op.drop_table('team_members')
    op.drop_index('ix_tasks_team_due', table_name='tasks', postgresql_where=sa.text('deleted_at IS NULL'))
    op.drop_index('ix_tasks_pending_judgment', table_name='tasks', postgresql_where=sa.text('judged_at IS NULL AND deleted_at IS NULL'))
    op.drop_table('tasks')
    op.drop_table('teams')
