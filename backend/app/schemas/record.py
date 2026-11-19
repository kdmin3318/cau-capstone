from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
from app.schemas.project import PersonBrief, TaskBrief

RecordKind = Literal["FEEDBACK", "MEETING", "CHAT", "DECISION", "MATERIAL"]
RECORD_BODY_MAX = 20000
RECORD_TASKS_MAX = 10


def _strip_title(v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip()
    if not v:
        raise ValueError("제목을 적어 주세요.")
    return v


def _strip_source(v: str | None) -> str | None:
    if v is None:
        return None
    return v.strip() or None


def _dedupe_ids(v: list[int] | None) -> list[int] | None:
    if v is None:
        return None
    out = list(dict.fromkeys(v))
    if len(out) > RECORD_TASKS_MAX:
        raise ValueError(f"관련 작업은 {RECORD_TASKS_MAX}개까지 연결할 수 있어요.")
    return out


class RecordCreate(RequestModel):
    kind: RecordKind = Field(description="FEEDBACK 피드백 · MEETING 회의록 · CHAT 카톡 대화 · DECISION 결정 · MATERIAL 자료")
    title: str = Field(min_length=1, max_length=100)
    source: str | None = Field(default=None, max_length=50, description="누가 (교수님·멘토·조교…). 없으면 비워 두기")
    occurred_on: date | None = Field(default=None, description="언제. 비우면 오늘 (한국 시간)")
    body: str = Field(default="", max_length=RECORD_BODY_MAX, description="마크다운")
    task_ids: list[int] = Field(default_factory=list, description="관련 작업 (10개까지)")

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return _strip_title(v)

    @field_validator("source")
    @classmethod
    def _source(cls, v):
        return _strip_source(v)

    @field_validator("task_ids")
    @classmethod
    def _tasks(cls, v):
        return _dedupe_ids(v)


class RecordUpdate(RequestModel):
    """자동 저장. 보낸 칸만 바꿈 (source·occurred_on은 null로 보내면 비움/오늘)."""

    kind: RecordKind | None = None
    title: str | None = Field(default=None, min_length=1, max_length=100)
    source: str | None = Field(default=None, max_length=50)
    occurred_on: date | None = None
    body: str | None = Field(default=None, max_length=RECORD_BODY_MAX)
    task_ids: list[int] | None = None
    base_version: int | None = Field(
        default=None, description="불러올 때의 version. 보내면 그사이 다른 사람이 저장했을 때 409 VERSION_CONFLICT"
    )

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return _strip_title(v)

    @field_validator("source")
    @classmethod
    def _source(cls, v):
        return _strip_source(v)

    @field_validator("task_ids")
    @classmethod
    def _tasks(cls, v):
        return _dedupe_ids(v)


class RecordSummary(BaseModel):
    id: int
    kind: str
    title: str
    preview: str = Field(description="본문 앞부분 한 줄 (목록 제목 아래 회색 글씨, 60자)")
    source: str | None
    occurred_on: date
    tasks: list[TaskBrief]
    created_by: PersonBrief
    updated_at: datetime


class RecordOut(RecordSummary):
    body: str
    version: int
    last_edited_by: PersonBrief
    can_delete: bool = Field(description="쓴 사람이나 조장이면 true")


class RecordList(BaseModel):
    counts: dict[str, int] = Field(description="ALL · FEEDBACK · MEETING · CHAT · DECISION · MATERIAL (탭 숫자, 필터와 상관없이 전체)")
    total: int = Field(0, description="kind·task_id 조건에 맞는 기록 수 (limit 전). 작업 페이지 '관련 기록 N개 · 전체 보기'")
    items: list[RecordSummary]


class KakaoImportOut(BaseModel):
    title: str = Field(description="제안 제목 (대화방 이름 또는 '카톡 대화')")
    occurred_on: date | None = Field(description="대화 첫날")
    body: str = Field(description="'- 15:12 이름: 메시지' 줄로 정리한 본문. 새 기록 창에 채워 넣기")
    message_count: int
    omitted_count: int = Field(description="너무 길어서 앞에서 뺀 메시지 수 (최근 대화를 남김)")
    message_trimmed: bool = Field(description="메시지 하나가 혼자 너무 길어서 그 메시지 앞부분을 뺐음 (본문에 안내 문구가 들어 있음)")
