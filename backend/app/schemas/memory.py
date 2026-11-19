from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import RequestModel
from app.schemas.project import PersonBrief

MEMORY_MAX = 10_000


class RecordRef(BaseModel):
    id: int
    title: str
    kind: str = Field(description="FEEDBACK · MEETING · CHAT · DECISION · MATERIAL")
    deleted: bool = False


class MemoryLine(BaseModel):
    """메모 한 줄의 출처 (11/17 인준: 새 메모 화면)."""

    index: int = Field(description="body를 줄바꿈으로 나눴을 때 몇 번째 줄인지 (0부터)")
    text: str = Field(description="줄 내용 ('- ' 뺀 것)")
    section: str = Field(description="속한 칸 (## 제목). 칸 밖이면 빈 문자열")
    kind: Literal["RECORD", "CHAT", "HUMAN"] = Field(description="기록에서 / 채팅에서 / 사람이 씀")
    records: list[RecordRef] = Field(description="RECORD: 근거 기록 (눌러서 /records/:id로)")
    chat_message_ids: list[int] = Field(description="CHAT: 그 줄을 쓴 채팅 메시지 id")
    author: PersonBrief | None = Field(description="HUMAN: 그 줄을 쓴 사람 (버전 기록으로 찾음, 모르면 null)")
    needs_check: bool = Field(description="'(확인 필요)' 줄: AI가 사람 줄과 다른 내용을 찾아서 붙임")


class PendingInfo(BaseModel):
    count: int = Field(description="AI가 읽을 새 기록 수 → '새 기록 N개를 읽는 중이에요'")
    records: list[RecordRef] = Field(description="그 기록들 (오래된 것부터, 앞 50개) → 펼쳐 보기")
    waiting_consent: int = Field(description="쓴 사람이 외부 AI 전송에 동의하지 않아서 못 읽는 기록 수. 동의하면 다시 읽음")
    estimated_seconds: int = Field(description="예상 소요 시간 (최근 AI 호출 평균 × 읽을 묶음 수)")


class RefreshInfo(BaseModel):
    status: Literal["IDLE", "RUNNING", "DONE", "FAILED"] = Field(
        description="RUNNING: 누군가 누른 '지금 반영'을 읽는 중 → 메모 흐리게, 몇 초마다 GET. DONE/FAILED: 마지막 결과")
    started_at: datetime | None
    finished_at: datetime | None


class MemoryOut(BaseModel):
    body: str = Field(description="마크다운. 처음엔 '## 정한 것 / ## 일정 / ## 피드백 / ## 역할' 빈 칸")
    version: int
    updated_by: PersonBrief | None = Field(description="마지막으로 고친 사람. null이면 AI 팀원")
    updated_at: datetime
    ai_pending: bool = Field(description="AI가 아직 안 읽은 기록이 있음 → '새 기록이 있어요 · 지금 반영' 버튼")
    ai_available: bool = Field(description="false면 '지금 반영' 버튼 숨기기 (서버 AI 설정 없음)")
    lines: list[MemoryLine] = Field(description="내용 줄마다 출처 (제목·빈 줄 제외)")
    pending: PendingInfo
    refresh: RefreshInfo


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
    records: list[RecordRef] = Field(default_factory=list, description="record_ids의 제목·종류 (변경 이력에 바로 표시)")
    chat_message_id: int | None = Field(None, description="source=CHAT: 채팅 중 AI 팀원이 고친 메시지")
    created_at: datetime


class RevisionOut(RevisionSummary):
    body: str


class RefreshOut(MemoryOut):
    changed: bool = Field(description="이번에 AI가 메모를 고쳤는지")
