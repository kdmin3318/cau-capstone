"""큰 단계와 계획 초안 (11/16 회의, 11/17 인준)."""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProjectPhase(Base):
    """큰 단계. 작업이 없어도 저장 (daily는 가까운 작업만 만들고 나중은 큰 단계로 남김). 팀 홈 단계 흐름."""

    __tablename__ = "project_phases"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_project_phases_dates"),
        Index("ix_project_phases_team", "team_id", "position", postgresql_where=text("deleted_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, server_default="")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanDraft(Base):
    """계획 초안 (서버 저장). INITIAL: 첫 계획 / REVISION: 대화 후 계획 수정 초안.
    data는 화면이 고친 초안 그대로 (반영할 때 검사). 반영하면 APPLIED라 같은 초안을 두 번 넣지 못함."""

    __tablename__ = "plan_drafts"
    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'APPLIED', 'DISCARDED')", name="ck_plan_drafts_status"),
        CheckConstraint("kind IN ('INITIAL', 'REVISION')", name="ck_plan_drafts_kind"),
        Index("uq_plan_drafts_open", "team_id", "kind", unique=True, postgresql_where=text("status = 'OPEN'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False, server_default="INITIAL")
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="OPEN")
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    applied_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AiDeliverable(Base):
    """AI 팀원이 만든 결과물 (11/17). 형식(REPORT 보고서 / PPT 발표 초안)마다 버전이 쌓임.
    content: REPORT {title, summary, sections:[{heading, body, sources}]} / PPT {title, slides:[{title, bullets, note, sources}]}"""

    __tablename__ = "ai_deliverables"
    __table_args__ = (
        CheckConstraint("format IN ('REPORT', 'PPT')", name="ck_ai_deliverables_format"),
        CheckConstraint("status IN ('RUNNING', 'DONE', 'FAILED')", name="ck_ai_deliverables_status"),
        Index("ix_ai_deliverables_task", "task_id", "format", "version"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[dict | None] = mapped_column(JSONB)
    source_keys: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    skipped: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")  # 동의가 없어서 뺀 자료
    model: Mapped[str | None] = mapped_column(String(80))
    error: Mapped[str | None] = mapped_column(String(200))
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 11/20: 뒤에서 만들기 (RUNNING → DONE·FAILED)
