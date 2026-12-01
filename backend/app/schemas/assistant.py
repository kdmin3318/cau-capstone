from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
from app.services.assistant import QUESTION_MAX


class AskRequest(RequestModel):
    question: str = Field(min_length=1, max_length=QUESTION_MAX)

    @field_validator("question")
    @classmethod
    def _q(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("질문을 입력해 주세요.")
        return v


class SourceOut(BaseModel):
    type: str = Field(description="COMMENT(댓글) · TASK(작업) · CALENDAR(팀 달력) · MEMORY(AI 팀원 기억)")
    label: str = Field(description="화면에 그대로: '경쟁 브랜드 자료조사 · 서연 댓글 10/16', '팀 달력'")
    task_id: int | None = None
    task_title: str | None = None
    author: dict | None = Field(default=None, description="COMMENT일 때 {user_id, name}")
    at: datetime | None = Field(default=None, description="COMMENT일 때 쓴 시각")


class QuoteOut(BaseModel):
    text: str = Field(description="원문에 실제로 있는 문장 (서버가 확인함)")
    source: SourceOut


class TaskCard(BaseModel):
    id: int
    title: str
    assignees: list[dict] = Field(description="[{user_id, name}]")
    due_at: datetime
    due_label: str = Field(description="예: 10/20")
    status: str


class MemoryUpdateOut(BaseModel):
    """대화 중 AI 팀원이 기억에 적은 것 (11/16 회의). 채팅에 'AI 팀원 기억에 적었어요: …' + [되돌리기]."""

    summary: str = Field(description="'AI 팀원 기억에 적었어요: 중간 점검 12/4'")
    lines: list[str] = Field(description="새로 적은 줄 (사람 줄과 다르면 '(확인 필요) …' 줄)")
    version: int = Field(description="적은 뒤의 메모 version")
    undone: bool = Field(description="이미 되돌렸으면 true → [되돌리기] 숨기기")


class AnswerOut(BaseModel):
    answer: str
    advice: str = Field(default="", description="조언 (11/21). '어떻게 하면 좋을까' 같은 질문에만. 팀 기록이 아니라 AI 팀원의 제안이라 "
                        "답과 떼어서 'AI 팀원 조언' 표시로 보여 주기. 없으면 빈 문자열")
    quote: QuoteOut | None = None
    sources: list[SourceOut] = []
    tasks: list[TaskCard] = Field(default=[], description="작업 목록으로 답할 때 카드 (DB 값으로 만듦)")
    memory_update: MemoryUpdateOut | None = Field(None, description="이 대화에서 AI 팀원 기억에 적었으면")


class UndoMemoryOut(BaseModel):
    undone_lines: list[str]
    memory_version: int


class MessageOut(BaseModel):
    id: int
    question: str
    answer: AnswerOut
    created_at: datetime


class AssistantOverview(BaseModel):
    available: bool
    unavailable_code: str | None = Field(description="AI_OFF · CONSENT_REQUIRED · DAILY_LIMIT")
    unavailable_message: str | None
    task_count: int
    subtitle: str = Field(description="채팅 창 제목 아래 한 줄")
    remaining_today: int
    ai_usage: dict | None = Field(default=None, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature} (11/20: 횟수 대신 이걸 보여 주기)")
    suggestions: list[str] = Field(description="입력창 위 추천 질문 칩")
    notice: str
