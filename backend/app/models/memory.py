"""팀 메모 = AI 팀원의 '기억' (11/12, 동민 설계 2단계).

Claude Code의 메모리(CLAUDE.md)처럼 **프로젝트마다 마크다운 문서 하나**.
- AI 팀원은 답하거나 계획 초안을 만들 때 항상 이 메모를 먼저 읽음
- 팀원이 '지금 반영'을 누르면 AI가 새 기록을 읽고 메모를 직접 고침 (확인 단계 없음).
  1분 주기 자동 반영은 11/15 회의에서 뺌 (배포 때 호출이 많아짐)
- AI는 자기가 넣은 줄만 바꾸거나 지움. 사람이 쓴 줄과 다르면 '(확인 필요)' 줄을 따로 붙임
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

MEMORY_SOURCES = ("INIT", "HUMAN", "AI", "REVERT", "CHAT")  # CHAT: 채팅 중 AI 팀원이 고침


class TeamMemory(Base):
    __tablename__ = "team_memories"
    __table_args__ = (
        CheckConstraint("char_length(body) <= 10000", name="ck_team_memories_body_length"),
        CheckConstraint("refresh_status IN ('IDLE', 'RUNNING', 'DONE', 'FAILED')", name="ck_team_memories_refresh_status"),
    )

    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    # 마지막으로 고친 사람. NULL이면 AI 팀원
    updated_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # 기록이 마지막으로 바뀐 때 / AI가 그때까지 반영한 때 (다르면 '지금 반영' 버튼을 보여 줌)
    records_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ai_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # AI가 넣고 아직 사람이 손대지 않은 줄 → 어느 기록에서 나왔는지 {줄(비교용): [기록 id]}
    # AI는 이 줄만 바꾸거나 지울 수 있음 (동민 #32 리뷰: 사람이 고친 게 이긴다). 기록을 지우면 그 기록에서만 나온 줄도 뺌
    # 값의 숫자는 기록 id, "chat:12"는 채팅 메시지 12에서 AI 팀원이 쓴 줄 (11/17)
    ai_lines: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    # 쓴 사람이 외부 AI 전송에 동의하지 않아서 건너뛴 기록 id. 나중에 동의하면 다시 읽음 (11/16 회의)
    ai_skipped: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    # 16,000자보다 긴 기록을 나눠 읽는 중이면 {"id": 기록 id, "offset": 다음에 읽을 글자 위치, "updated_at": 기록 수정 시각}
    ai_cursor: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    # 계획 만들기 전에 읽은 채팅의 마지막 시각 (11/20 동민 #45: 채팅에서만 정한 것도 계획에 들어가게)
    chat_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # '지금 반영' 상태 (11/17 인준: 새로고침 없이 화면 갱신, 다른 팀원 화면에도 '읽는 중')
    refresh_status: Mapped[str] = mapped_column(String(8), nullable=False, server_default="IDLE")
    refresh_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemoryRevision(Base):
    """메모가 바뀔 때마다 한 줄. body는 그 버전의 전체 글 (되돌리기용)."""

    __tablename__ = "memory_revisions"
    __table_args__ = (
        UniqueConstraint("team_id", "version", name="uq_memory_revisions_team_version"),
        CheckConstraint("source IN ('INIT', 'HUMAN', 'AI', 'REVERT', 'CHAT')", name="ck_memory_revisions_source"),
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
