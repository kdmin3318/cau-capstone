from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import RequestModel
from app.schemas.project import PersonBrief

MEMORY_MAX = 10_000


class MemoryOut(BaseModel):
    body: str = Field(description="마크다운. 처음엔 '## 정한 것 / ## 일정 / ## 피드백 / ## 역할' 빈 칸")
    version: int
    updated_by: PersonBrief | None = Field(description="마지막으로 고친 사람. null이면 AI 팀원")
    updated_at: datetime
    ai_pending: bool = Field(description="AI가 아직 안 읽은 기록이 있음 → '새 기록이 있어요 · 지금 반영' 버튼")
    ai_available: bool = Field(description="false면 '지금 반영' 버튼 숨기기 (서버 AI 설정 없음)")


class MemorySave(RequestModel):
    body: str = Field(max_length=MEMORY_MAX)
    base_version: int | None = Field(default=None, description="불러올 때의 version. 다르면 409 VERSION_CONFLICT")


class MemoryRevert(RequestModel):
    version: int = Field(ge=1, description="되돌릴 버전")
    base_version: int | None = None


class RevisionSummary(BaseModel):
    version: int
    source: str = Field(description="INIT 처음 · HUMAN 사람 · AI AI 팀원 · REVERT 되돌림")
    edited_by: PersonBrief | None
    summary: str = Field(description="예: '2줄 추가' · AI면 '중간 발표 날짜를 11/27로 바꿈'")
    record_ids: list[int] = Field(description="AI가 읽은 기록 (기록 링크)")
    created_at: datetime


class RevisionOut(RevisionSummary):
    body: str


class RefreshOut(MemoryOut):
    changed: bool = Field(description="이번에 AI가 메모를 고쳤는지")
