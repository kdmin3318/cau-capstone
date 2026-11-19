"""팀 기록 (11/12, 'AI 팀원 화면' 시안 '기록' 탭).

교수님·멘토 피드백, 회의록, 카톡 대화, 정한 것, 자료를 팀이 남겨 두는 곳.
AI 팀원이 읽고 기억에 담음 (기억은 다음 단계). 팀원 누구나 보고 고칠 수 있음 (자동 저장, version으로 덮어쓰기 막기).
"""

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
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

RECORD_KINDS = ("FEEDBACK", "MEETING", "CHAT", "DECISION", "MATERIAL")
RECORD_KINDS_SQL = "(" + ", ".join(f"'{k}'" for k in RECORD_KINDS) + ")"


class TeamRecord(Base):
    __tablename__ = "team_records"
    __table_args__ = (
        CheckConstraint(f"kind IN {RECORD_KINDS_SQL}", name="ck_team_records_kind"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 100", name="ck_team_records_title_length"),
        CheckConstraint("char_length(body) <= 20000", name="ck_team_records_body_length"),
        Index("ix_team_records_team_date", "team_id", "occurred_on", postgresql_where=text("deleted_at IS NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False)
    # FEEDBACK 피드백 · MEETING 회의록 · CHAT 카톡 대화 · DECISION 결정 · MATERIAL 자료
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    # '누가' (교수님, 멘토, 조교…). 회의록·결정은 비워도 됨
    source: Mapped[str | None] = mapped_column(String(50))
    # '언제' (그 일이 있었던 날). 목록은 이 날짜 순
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    last_edited_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecordTask(Base):
    """기록 ↔ 관련 작업 (여러 개). 작업이 지워져도 연결은 남기고 '지운 작업'으로 보여 줌."""

    __tablename__ = "record_tasks"
    __table_args__ = (Index("ix_record_tasks_task", "task_id"),)

    record_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("team_records.id", ondelete="CASCADE"), primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
