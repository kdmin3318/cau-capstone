"""알림 (11/09). 미제출 대응 흐름(중간 발표 8번 슬라이드)의 '알림'과 '응답'을 담습니다.

흐름
- 중간 점검(CHECKIN): 시작~마감의 절반이 지났는데 내용이 비어 있으면 담당자에게 "어떻게 돼 가요?"
- 미제출(MISSED): 마감 판정이 미제출이면 담당자에게 먼저 알림 (조장에게 바로 가지 않음)
- 응답: 진행 중(IN_PROGRESS) / 도움 요청(HELP) / 연장 요청(EXTEND)
- 24시간 응답 없음 → 조장에게 LEADER_ALERT + 작업에 NO_RESPONSE 표시 (조장 화면의 띠)
- 도움·연장 요청 → 조장에게 HELP_REQUESTED / EXTENSION_REQUESTED
- 재배정 → 새 담당자에게 REASSIGNED, 원래 담당자에게 REASSIGNED_AWAY
- 팀원이 스스로 나가거나 탈퇴해서 담당자가 빈 작업 → 조장에게 UNASSIGNED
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
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.codes import sql_in

NOTIFICATION_TYPES = (
    "CHECKIN",
    "MISSED",
    "LEADER_ALERT",
    "HELP_REQUESTED",
    "EXTENSION_REQUESTED",
    "REASSIGNED",
    "REASSIGNED_AWAY",
    "UNASSIGNED",
    "ASSIGNED",  # 11/21: 남이 나를 담당으로 정함 (한 번 행동에 하나, 안 읽은 건 합침)
    "ASSIGNEE_REMOVED",  # 담당에서 빠짐
    "EXTENSION_APPROVED",  # 조장이 연장 요청을 승인 → 요청한 사람에게
)
# 담당자가 답할 수 있는 알림
RESPONDABLE_TYPES = ("CHECKIN", "MISSED")
RESPONSES = ("IN_PROGRESS", "HELP", "EXTEND")
# 스케줄러가 만드는 알림: 같은 작업·사람·종류는 한 번만 (여러 번 돌아도 중복 없음)
ONCE_TYPES = ("CHECKIN", "MISSED", "LEADER_ALERT")
ONCE_TYPES_SQL = f"type IN {sql_in(ONCE_TYPES)}"  # 부분 인덱스 조건 (ON CONFLICT에서도 이 글자 그대로 씀)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(f"type IN {sql_in(NOTIFICATION_TYPES)}", name="ck_notifications_type"),
        CheckConstraint(f"response IS NULL OR response IN {sql_in(RESPONSES)}", name="ck_notifications_response"),
        Index("ix_notifications_user_time", "user_id", "created_at"),
        Index(
            "uq_notifications_once",
            "task_id",
            "user_id",
            "type",
            unique=True,
            postgresql_where=text(ONCE_TYPES_SQL),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="RESTRICT"))
    type: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    # 알림을 일으킨 사람 (도움 요청한 팀원, 재배정한 조장). 시스템이면 비어 있음
    actor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"))
    # 담당자 응답
    response: Mapped[str | None] = mapped_column(String(12))
    response_note: Mapped[str | None] = mapped_column(String(300))
    requested_due_date: Mapped[date | None] = mapped_column(Date)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 여러 작업을 한 알림으로 묶을 때 {"task_ids": [...]} (ASSIGNED·ASSIGNEE_REMOVED)
    data: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AttentionDismissal(Base):
    """조장이 띠에서 '확인했어요'로 내린 항목 중 표시(flag)가 없는 것: 연장 요청, 담당자 없음 (PR #22 리뷰).

    key 예: EXT:45 (연장 요청에 답한 알림 45), NA:7:1731300000 (작업 7이 그 시각에 담당자를 잃음 →
    나중에 또 비면 다른 key라 다시 뜸)
    """

    __tablename__ = "attention_dismissals"
    __table_args__ = (UniqueConstraint("team_id", "key", name="uq_attention_dismissals_team_key"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    team_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False)
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    dismissed_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
