"""작업과 작업에 딸린 테이블 (DB 설계서 3.9~3.20 중 P0-a에 필요한 것).

- tasks: 작업 (상태는 하나)
- task_assignees: 담당자 (여러 명, 담당 기간마다 한 줄)
- task_pages: 작업 본문 (마크다운 텍스트, 10/12 회의로 JSON에서 변경)
- attachments: 링크 (파일은 P0-b)
- submissions: 완료하기·자동 제출 때마다 그 순간 본문을 복사
- task_status_logs: 상태 변경 기록
- task_flags: 지각 같은 표시
- task_edit_logs: 작업 정보(제목, 담당자, 마감 등) 변경 기록
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.codes import (
    ASSIGNEE_END_REASONS,
    ASSIGNEE_START_REASONS,
    ASSIGNEE_STATUSES,
    ATTACHMENT_KINDS,
    DELIVERABLE_TYPES,
    EDIT_FIELDS,
    FLAG_CLEAR_REASONS,
    FLAG_TYPES,
    PERMANENT_FLAGS,
    STATUS_REASONS,
    SUBMISSION_KINDS,
    TASK_STATUSES,
    sql_in,
)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _user_fk(nullable: bool = False) -> Mapped:
    return mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=nullable)


def _task_fk() -> Mapped[int]:
    return mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(f"status IN {sql_in(TASK_STATUSES)}", name="ck_tasks_status"),
        CheckConstraint(f"deliverable_type IN {sql_in(DELIVERABLE_TYPES)}", name="ck_tasks_deliverable_type"),
        CheckConstraint("jsonb_typeof(completion_criteria) = 'array'", name="ck_tasks_criteria_array"),
        # 마감 날짜(한국 시간)가 시작일보다 빠를 수 없음
        CheckConstraint(
            "(due_at AT TIME ZONE 'Asia/Seoul')::date >= start_date", name="ck_tasks_due_after_start"
        ),
        Index("ix_tasks_team_due", "team_id", "due_at", postgresql_where=text("deleted_at IS NULL")),
        # 마감 판정 스케줄러가 찾는 작업
        Index(
            "ix_tasks_pending_judgment",
            "due_at",
            postgresql_where=text("judged_at IS NULL AND deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    deliverable_type: Mapped[str] = mapped_column(String(10), nullable=False, server_default="TEXT")
    completion_criteria: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    # 사람이 직접 체크·해제한 완료 조건 (12/4, 0023): {"0": {"text", "checked", "by", "at"}}. AI 충족은 여기 안 넣고 화면에서 합침
    criteria_checks: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # 속한 큰 단계 (11/17). 단계를 지우면 작업은 남고 여기만 비움
    phase_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("project_phases.id", ondelete="SET NULL"))
    # AI 팀원이 맡은 작업 (11/17): {formats: ["보고서","PPT"], instructions, sources: [{kind, id, title}]}.
    # 사람 담당자가 없어서 마감 판정·중간 점검·'담당자 없음' 목록에서 빠짐
    ai_assignment: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # 없으면 JSON null이 아니라 진짜 NULL
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="NOT_STARTED")
    last_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 마감 판정을 끝낸 시각. 비어 있으면 아직 판정 전 (두 번 판정하지 않음)
    judged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int] = _user_fk()
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    __table_args__ = (
        # 같은 프로젝트 멤버만 담당자가 될 수 있음
        ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["team_members.team_id", "team_members.user_id"],
            name="fk_task_assignees_team_member",
            ondelete="RESTRICT",
        ),
        CheckConstraint(f"status IN {sql_in(ASSIGNEE_STATUSES)}", name="ck_task_assignees_status"),
        CheckConstraint(
            f"start_reason IN {sql_in(ASSIGNEE_START_REASONS)}", name="ck_task_assignees_start_reason"
        ),
        CheckConstraint(
            f"end_reason IS NULL OR end_reason IN {sql_in(ASSIGNEE_END_REASONS)}",
            name="ck_task_assignees_end_reason",
        ),
        CheckConstraint(
            "(ended_at IS NULL) = (end_reason IS NULL) AND (status = 'ENDED') = (ended_at IS NOT NULL)",
            name="ck_task_assignees_ended",
        ),
        # 같은 사람이 같은 작업을 동시에 두 번 맡지 않음
        Index(
            "uq_task_assignees_current",
            "task_id",
            "user_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_task_assignees_active_user", "user_id", postgresql_where=text("status = 'ACTIVE'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    team_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="ACTIVE")
    assigned_by: Mapped[int] = _user_fk()
    start_reason: Mapped[str] = mapped_column(String(15), nullable=False, server_default="INITIAL")
    started_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(String(15))
    self_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class TaskPage(Base):
    __tablename__ = "task_pages"

    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    # 마크다운 글자 그대로 (10/12 회의: JSON → 텍스트)
    content: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # 저장할 때마다 1씩 올라감. 동시 수정 막기에 사용
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_edited_by: Mapped[int | None] = _user_fk(nullable=True)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TaskPageRevision(Base):
    """본문 버전 (11/17). 같은 사람이 10분 안에 이어서 자동 저장하면 한 줄로 합침 (previous는 합치기 전 처음 글)."""

    __tablename__ = "task_page_revisions"
    __table_args__ = (Index("ix_task_page_revisions_task_time", "task_id", "saved_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    page_version: Mapped[int] = mapped_column(Integer, nullable=False)  # 이 버전을 마지막으로 저장했을 때 page.version
    content: Mapped[str] = mapped_column(Text, nullable=False)
    previous: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    summary: Mapped[str] = mapped_column(String(100), nullable=False, server_default="")
    edited_by: Mapped[int] = _user_fk()
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint(f"kind IN {sql_in(ATTACHMENT_KINDS)}", name="ck_attachments_kind"),
        CheckConstraint(
            "(kind = 'FILE' AND storage_key IS NOT NULL) OR (kind = 'LINK' AND url IS NOT NULL)",
            name="ck_attachments_kind_fields",
        ),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="ck_attachments_size"),
        CheckConstraint(
            "extract_status IS NULL OR extract_status IN ('READABLE', 'UNREADABLE', 'FAILED')",
            name="ck_attachments_extract_status",
        ),
        Index("ix_attachments_task_active", "task_id", postgresql_where=text("deleted_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    uploader_id: Mapped[int] = _user_fk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    # 링크 제목 또는 파일 이름
    original_name: Mapped[str | None] = mapped_column(String(255))
    storage_key: Mapped[str | None] = mapped_column(String(500))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    url: Mapped[str | None] = mapped_column(Text)
    # 파일에서 뽑아낸 글 (PPT·Word·PDF 등). AI 완료 조건 확인에 씀. 링크는 NULL
    extracted_text: Mapped[str | None] = mapped_column(Text)
    # READABLE: 글을 뽑음 / UNREADABLE: 아직 못 읽는 형식(사진 등) / FAILED: 읽다가 실패
    extract_status: Mapped[str | None] = mapped_column(String(12))
    # 글을 못 뽑은 이유 (화면 표시용). 예: "파일에서 글을 찾지 못했어요. (그림으로만 된 PDF 등)"
    extract_note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created_at()
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        CheckConstraint(f"kind IN {sql_in(SUBMISSION_KINDS)}", name="ck_submissions_kind"),
        CheckConstraint("kind = 'AUTO' OR submitted_by IS NOT NULL", name="ck_submissions_submitter"),
        Index("ix_submissions_task_time", "task_id", text("submitted_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    # 완료하기를 누른 사람. 마감 시각 자동 제출이면 비어 있음
    submitted_by: Mapped[int | None] = _user_fk(nullable=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    page_version: Mapped[int] = mapped_column(Integer, nullable=False)
    # 그 순간의 본문 (마크다운)
    content_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    # 그 순간의 링크·파일 번호
    attachment_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), nullable=False, server_default=text("'{}'")
    )
    is_late: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    submitted_at: Mapped[datetime] = _created_at()


class TaskStatusLog(Base):
    __tablename__ = "task_status_logs"
    __table_args__ = (
        CheckConstraint(f"reason IN {sql_in(STATUS_REASONS)}", name="ck_task_status_logs_reason"),
        Index("ix_task_status_logs_task_time", "task_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(30), nullable=False)
    submission_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("submissions.id", ondelete="RESTRICT")
    )
    # 바꾼 사람. 마감 판정처럼 시스템이 바꿨으면 비어 있음
    changed_by: Mapped[int | None] = _user_fk(nullable=True)
    created_at: Mapped[datetime] = _created_at()


class TaskFlag(Base):
    __tablename__ = "task_flags"
    __table_args__ = (
        CheckConstraint(f"type IN {sql_in(FLAG_TYPES)}", name="ck_task_flags_type"),
        CheckConstraint(
            f"clear_reason IS NULL OR clear_reason IN {sql_in(FLAG_CLEAR_REASONS)}",
            name="ck_task_flags_clear_reason",
        ),
        CheckConstraint(
            f"type NOT IN {sql_in(PERMANENT_FLAGS)} OR cleared_at IS NULL", name="ck_task_flags_permanent"
        ),
        # 같은 작업·종류·사람의 켜진 표시는 하나
        Index(
            "uq_task_flags_active",
            "task_id",
            "type",
            text("COALESCE(user_id, 0)"),
            unique=True,
            postgresql_where=text("cleared_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    # 사람에게 붙는 표시면 그 사람. 지각처럼 작업 전체 표시면 비어 있음
    user_id: Mapped[int | None] = _user_fk(nullable=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    created_by: Mapped[int | None] = _user_fk(nullable=True)
    created_at: Mapped[datetime] = _created_at()
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleared_by: Mapped[int | None] = _user_fk(nullable=True)
    clear_reason: Mapped[str | None] = mapped_column(String(20))


class TaskEditLog(Base):
    __tablename__ = "task_edit_logs"
    __table_args__ = (
        CheckConstraint(f"field IN {sql_in(EDIT_FIELDS)}", name="ck_task_edit_logs_field"),
        Index("ix_task_edit_logs_task_time", "task_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    field: Mapped[str] = mapped_column(String(30), nullable=False)
    old_value: Mapped[object | None] = mapped_column(JSONB)
    new_value: Mapped[object | None] = mapped_column(JSONB)
    edited_by: Mapped[int] = _user_fk()
    self_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _created_at()


class TaskComment(Base):
    """task_comments · 댓글 (설계서 3.14). 담당이 아닌 팀원도 보고 쓸 수 있음. 지워도 '삭제된 댓글'로 남김."""

    __tablename__ = "task_comments"
    __table_args__ = (
        CheckConstraint("char_length(body) BETWEEN 1 AND 2000", name="ck_task_comments_body_length"),
        Index("ix_task_comments_task_time", "task_id", "created_at", postgresql_where=text("deleted_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = _task_fk()
    author_id: Mapped[int] = _user_fk()
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
