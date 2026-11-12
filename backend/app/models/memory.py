"""팀 메모 = AI 팀원의 '기억' (11/12, 동민 설계 2단계).

Claude Code의 메모리(CLAUDE.md)처럼 **프로젝트마다 마크다운 문서 하나**.
- AI 팀원은 답하거나 계획 초안을 만들 때 항상 이 메모를 먼저 읽음
- 기록이 저장되고 5분 동안 더 바뀌지 않으면 AI가 기록을 읽고 메모를 직접 고침 (확인 단계 없음)
- 팀원 누구나 바로 고칠 수 있음. 바뀔 때마다 버전이 남아서 되돌리기 한 번으로 원래대로
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

MEMORY_SOURCES = ("INIT", "HUMAN", "AI", "REVERT")


class TeamMemory(Base):
    __tablename__ = "team_memories"
    __table_args__ = (CheckConstraint("char_length(body) <= 10000", name="ck_team_memories_body_length"),)

    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    # 마지막으로 고친 사람. NULL이면 AI 팀원
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # 기록이 마지막으로 바뀐 때 / AI가 그때까지 반영한 때 / AI가 마지막으로 실패한 때 (30분 뒤 다시, 성공하면 비움)
    records_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemoryRevision(Base):
    """메모가 바뀔 때마다 한 줄. body는 그 버전의 전체 글 (되돌리기용)."""

    __tablename__ = "memory_revisions"
    __table_args__ = (
        UniqueConstraint("team_id", "version", name="uq_memory_revisions_team_version"),
        CheckConstraint("source IN ('INIT', 'HUMAN', 'AI', 'REVERT')", name="ck_memory_revisions_source"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    edited_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    summary: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    # AI가 고칠 때 읽은 기록들
    record_ids: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
