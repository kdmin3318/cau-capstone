"""AI 완료 조건 확인 (DB 설계서 v0.5 3.16, 3.17).

- llm_evaluations: 완료하기 때의 판정(JUDGE)과 상태를 바꾸지 않는 미리 확인(PREVIEW)
- llm_evaluation_items: 완료 조건 한 줄마다의 결과 (충족 / 미충족 / 판단 불가)

설계서와 다른 점 (v0.6에 반영 예정):
- 미리 확인은 본문 수정 기록(task_page_revisions)을 아직 만들지 않아서, revision_id 대신
  확인한 본문 버전(page_version)과 본문 사본(content_snapshot)을 남깁니다.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.codes import (
    LLM_ITEM_VERDICTS,
    LLM_PURPOSES,
    LLM_RESULTS,
    LLM_STATUSES,
    sql_in,
)


class LlmEvaluation(Base):
    __tablename__ = "llm_evaluations"
    __table_args__ = (
        CheckConstraint(f"purpose IN {sql_in(LLM_PURPOSES)}", name="ck_llm_evaluations_purpose"),
        CheckConstraint(f"status IN {sql_in(LLM_STATUSES)}", name="ck_llm_evaluations_status"),
        CheckConstraint(f"result IS NULL OR result IN {sql_in(LLM_RESULTS)}", name="ck_llm_evaluations_result"),
        # 판정은 제출본을, 미리 확인은 누른 사람과 본문 버전을 꼭 가짐
        CheckConstraint(
            "(purpose = 'JUDGE' AND submission_id IS NOT NULL) "
            "OR (purpose = 'PREVIEW' AND requested_by IS NOT NULL AND page_version IS NOT NULL)",
            name="ck_llm_evaluations_target",
        ),
        CheckConstraint("status <> 'DONE' OR result IS NOT NULL", name="ck_llm_evaluations_done_result"),
        Index("ix_llm_evaluations_task_purpose_time", "task_id", "purpose", text("requested_at DESC")),
        Index(
            "ix_llm_evaluations_retry",
            "status",
            postgresql_where=text("status IN ('PENDING', 'FAILED')"),
        ),
        Index("ix_llm_evaluations_input_hash", "input_hash"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    task_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tasks.id", ondelete="RESTRICT"), nullable=False)
    purpose: Mapped[str] = mapped_column(String(10), nullable=False)
    submission_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("submissions.id", ondelete="RESTRICT")
    )
    page_version: Mapped[int | None] = mapped_column(Integer)
    content_snapshot: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT"))
    criteria_snapshot: Mapped[list] = mapped_column(JSONB, nullable=False)
    model: Mapped[str] = mapped_column(String(50), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    pii_redacted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="PENDING")
    result: Mapped[str | None] = mapped_column(String(15))
    attempt_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LlmEvaluationItem(Base):
    __tablename__ = "llm_evaluation_items"
    __table_args__ = (
        CheckConstraint(f"verdict IN {sql_in(LLM_ITEM_VERDICTS)}", name="ck_llm_evaluation_items_verdict"),
        UniqueConstraint("evaluation_id", "criterion_index", name="uq_llm_evaluation_items_index"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("llm_evaluations.id", ondelete="CASCADE"), nullable=False
    )
    criterion_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    criterion_text: Mapped[str] = mapped_column(Text, nullable=False)
    verdict: Mapped[str] = mapped_column(String(12), nullable=False)
    quote: Mapped[str | None] = mapped_column(Text)
    quote_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    feedback: Mapped[str | None] = mapped_column(Text)
