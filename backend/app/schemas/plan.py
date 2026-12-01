from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
from app.schemas.project import PersonBrief
from app.schemas.task import _clean_criteria, _clean_title

PlanStyle = Literal["daily", "full"]


def _strip_optional(v: str | None) -> str | None:
    if v is None:
        return None
    return v.strip() or None


# ---------- 초안 받기 ----------

class PlanDraftRequest(RequestModel):
    final_due: date = Field(description="최종 마감 (오늘~1년 안)")
    style: PlanStyle = Field(default="daily", description="daily: 매일 보고 다음 일 정하기 (2주치 작업만) · "
                             "full: 처음에 나누고 각자 (마감까지 모든 단계에 작업)")
    outputs: list[str] = Field(default_factory=list, max_length=8, description="내야 하는 결과물 (예: ['발표 슬라이드', '보고서'])")
    team_size: int | None = Field(default=None, ge=1, le=20, description="팀원 수. 비우면 지금 팀원 수 (만든 직후엔 1명)")
    goal: str | None = Field(default=None, max_length=1000, description="만들 것·목표. 비우면 프로젝트 소개를 씀")
    way_of_working: str | None = Field(default=None, max_length=300, description="일하는 방식 더 적기 (예: '주 1회 회의')")
    note: str | None = Field(default=None, max_length=1000, description="이미 정한 것·교수님 요구 등")
    force: bool = Field(default=False, description="열린 초안을 다른 팀원이 방금 고쳤어도 새로 받기 (409 PLAN_DRAFT_IN_USE 뒤 확인했을 때만)")

    @field_validator("outputs")
    @classmethod
    def _outputs(cls, v: list[str]) -> list[str]:
        items = list(dict.fromkeys(o.strip() for o in v if o and o.strip()))
        if any(len(o) > 30 for o in items):
            raise ValueError("결과물 이름은 30자 이하로 적어 주세요.")
        return items

    @field_validator("goal", "way_of_working", "note")
    @classmethod
    def _optional(cls, v: str | None) -> str | None:
        return _strip_optional(v)


class PlanTask(BaseModel):
    title: str
    description: str = Field(description="한 문장 (작업 설명 칸에 넣을 것, 비어 있을 수 있음)")
    start_date: date
    due_date: date
    criteria: list[str] = Field(description="완료 조건 0~5개")


class PlanPhase(BaseModel):
    title: str
    description: str = Field("", description="이 단계에서 하는 일 한 문장 (11/17)")
    start_date: date
    end_date: date
    tasks: list[PlanTask] = Field(description="이 단계의 작업. daily면 나중 단계는 빈 목록(큰 단계)")


class PlanDraftOut(BaseModel):
    phases: list[PlanPhase] = Field(description="큰 단계와 그 안의 작업 (아직 저장 안 함)")
    note: str = Field(description="AI가 가정한 것 한두 문장")
    dropped: int = Field(description="이미 있는 작업과 겹치거나, 2주 뒤이거나, 개수를 넘어서 뺀 작업 수")
    final_due: date
    style: PlanStyle
    remaining_today: int = Field(description="'AI 팀원에게 받기'(조건 추천)와 같이 세는 오늘 남은 횟수")
    ai_usage: dict | None = Field(default=None, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature} (11/20: 횟수 대신 이걸 보여 주기)")
    draft_id: int = Field(description="서버에 저장된 초안 (11/17). 고치면 PUT /plan/drafts/{draft_id}, 넣을 때 draft_id 같이")
    draft_version: int


# ---------- 계획 넣기 (#35 InitialPlan 모양 그대로 받음. id·setup 같은 다른 칸은 무시) ----------

class PlanApplyTask(RequestModel):
    title: str = Field(min_length=1, max_length=100)
    due: date = Field(description="마감 날짜")
    start: date | None = Field(default=None, description="시작일. 비우면 오늘 (마감보다 늦으면 마감 날)")
    owner: int | str | None = Field(default=None, description="담당 user_id. ''·null이면 담당 미정 (11/21 회의: 넣는 사람에게 자동 배정 안 함)")
    owners: list[int] | None = Field(default=None, description="여러 명이면 이걸로 (owner보다 먼저)")
    conditions: list[str] | str = Field(default_factory=list, description="완료 조건. 목록 또는 줄바꿈으로 나눈 글")
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return _clean_title(v)

    @field_validator("conditions")
    @classmethod
    def _conditions(cls, v: list[str] | str) -> list[str]:
        return _clean_criteria(v.splitlines() if isinstance(v, str) else v)

    @field_validator("owner")
    @classmethod
    def _owner(cls, v: int | str | None) -> int | None:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        try:
            return int(v)
        except ValueError:
            raise ValueError("담당자를 다시 골라 주세요.") from None

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        return _strip_optional(v)

    @property
    def owner_ids(self) -> list[int]:
        if self.owners:
            return list(dict.fromkeys(self.owners))
        return [self.owner] if isinstance(self.owner, int) else []


class PlanApplyPhase(RequestModel):
    name: str = Field(default="", max_length=80, description="단계 이름. 있으면 단계로 저장 (작업이 없어도)")
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = Field(default=None, description="비우면 작업들의 가장 이른 시작일")
    end_date: date | None = Field(default=None, description="비우면 작업들의 가장 늦은 마감")
    tasks: list[PlanApplyTask] = Field(default_factory=list)


class PlanApplyRequest(RequestModel):
    phases: list[PlanApplyPhase] = Field(min_length=1, max_length=10)
    draft_id: int | None = Field(default=None, description="저장된 초안에서 넣을 때. 넣으면 그 초안은 '반영됨' → 두 번 못 넣음")
    draft_version: int | None = Field(default=None, description="불러온 초안 version. 그사이 바뀌었으면 409")


class PlanApplyOut(BaseModel):
    created: int
    task_ids: list[int]
    phase_ids: list[int] = Field(default_factory=list, description="저장한 큰 단계 (순서대로)")


# ---------- 초안 저장 (11/17) ----------

class PlanDraftSave(RequestModel):
    data: dict = Field(description="화면이 고친 초안 그대로 (반영할 때 검사)")
    base_version: int | None = Field(default=None, description="불러온 version. 다르면 409 VERSION_CONFLICT")


class PlanDraftCreate(RequestModel):
    kind: Literal["INITIAL", "REVISION"] = "INITIAL"
    data: dict
    force: bool = Field(default=False, description="열린 초안을 다른 팀원이 방금 고쳤어도 새로 받기 (409 PLAN_DRAFT_IN_USE 뒤 확인했을 때만)")


class PlanDraftStored(BaseModel):
    id: int
    kind: str = Field(description="INITIAL 첫 계획 · REVISION 대화 후 계획 수정")
    status: str = Field(description="OPEN · APPLIED · DISCARDED")
    data: dict = Field(description="처음 AI 초안이면 PlanDraftOut 모양(+final_due·style), 화면이 고친 뒤엔 화면이 보낸 모양")
    version: int
    created_by: PersonBrief | None = Field(default=None, description="이 초안을 받은 사람")
    updated_by: PersonBrief | None
    updated_at: datetime
    applied_at: datetime | None
    can_replace: bool = Field(default=True, description="내가 [다시 만들기]·버리기를 할 수 있나 (만든 사람·조장). "
                              "false면 버튼을 숨기고 보기·고치기만")


# ---------- 큰 단계 (11/17) ----------

class PhaseCreate(RequestModel):
    title: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    start_date: date
    end_date: date
    position: int | None = Field(default=None, ge=0, description="비우면 맨 뒤")


class PhaseUpdate(RequestModel):
    title: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    end_date: date | None = None
    position: int | None = Field(default=None, ge=0)


class PhaseOrder(RequestModel):
    ids: list[int] = Field(description="이 프로젝트 단계 id 전부를 원하는 순서대로")


class PhaseOut(BaseModel):
    id: int
    title: str
    description: str
    start_date: date
    end_date: date
    position: int
    task_count: int = Field(description="이 단계 작업 수 (지운 작업 제외)")
    done_count: int = Field(description="끝난 작업 수 (완료·제출됨)")
    current: bool = Field(description="오늘이 이 단계 기간 안 (팀 홈 단계 흐름에서 강조)")


class SplitRequest(RequestModel):
    phase_id: int | None = Field(default=None, description="저장된 단계. 없으면 아래 이름·기간 (아직 초안인 단계)")
    title: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    end_date: date | None = None
    hint: str | None = Field(default=None, max_length=300, description="팀원이 덧붙일 말 (예: '설문은 빼 줘')")


class SplitPhaseRef(BaseModel):
    id: int | None
    title: str
    start_date: date
    end_date: date


class SplitOut(BaseModel):
    phase: SplitPhaseRef
    tasks: list[PlanTask] = Field(description="독립 작업 2~6개 (저장 안 함). 담당은 화면에서 골라 POST tasks(phase_id 포함) 또는 계획 넣기")
    note: str
    dropped: int
    remaining_today: int
    memory_refresh: dict | None = Field(default=None, description="만들기 전에 기억을 먼저 정리한 결과 {records, chats, changed, failed} (11/20). "
                                          "changed면 'AI 팀원 기억을 먼저 정리했어요' 안내")
    ai_usage: dict | None = Field(default=None, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature} (11/20: 횟수 대신 이걸 보여 주기)")


# ---------- 대화 후 계획 수정 초안 (11/17) ----------

class RevisionRequest(RequestModel):
    request: str | None = Field(default=None, max_length=500,
                                description="바뀐 상황 (선택, 11/21부터). 없으면 기억·최근 대화와 지금 계획을 비교해서 제안")
    message_id: int | None = Field(default=None, description="이 채팅 대화를 같이 보고 고치기 (내 대화만)")
    force: bool = Field(default=False, description="열린 수정안을 다른 팀원이 방금 고쳤어도 새로 받기 (409 PLAN_DRAFT_IN_USE 뒤 확인했을 때만)")


class RevisionChange(BaseModel):
    key: str = Field(description="화면 목록 key (c1, c2 …)")
    op: Literal["add", "update", "delete"]
    target: Literal["task", "phase"]
    id: int | None = Field(description="update·delete: 작업 또는 단계 id")
    before: dict | None = Field(description="update·delete: 지금 값 {title, description, start_date, due_date, criteria, phase_id, status} → '전'")
    after: dict = Field(description="add·update: 바뀌는 칸만 {title, description, start_date, due_date, criteria, phase_id} → '후'. "
                        "단계는 due_date가 끝나는 날")
    reason: str
    evidence: str = Field(default="", description="근거 (예: \"기억: 일정 '12/9 리허설'\", \"대화 11/21\", \"요청\") → 제안 옆에 작게")


class RevisionDraftOut(BaseModel):
    draft_id: int | None = Field(description="초안 (kind=REVISION). 고치면 PUT /plan/drafts/{id}, 반영할 때 같이. "
                                 "고칠 게 없으면(up_to_date) null")
    draft_version: int | None
    up_to_date: bool = Field(default=False, description="true면 바꿀 곳 없음 → note('지금 계획이 기억과 맞아요')만 보여 주기")
    changes: list[RevisionChange]
    note: str
    remaining_today: int
    memory_refresh: dict | None = Field(default=None, description="만들기 전에 기억을 먼저 정리한 결과 {records, chats, changed, failed} (11/20). "
                                          "changed면 'AI 팀원 기억을 먼저 정리했어요' 안내")
    ai_usage: dict | None = Field(default=None, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature} (11/20: 횟수 대신 이걸 보여 주기)")


class RevisionApplyChange(RequestModel):
    op: Literal["add", "update", "delete"]
    target: Literal["task", "phase"]
    id: int | None = Field(default=None, description="update·delete에 필요")
    title: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    due_date: date | None = Field(default=None, description="작업 마감 또는 단계 끝나는 날")
    criteria: list[str] | None = None
    phase_id: int | None = Field(default=None, description="작업: 넣을 단계")
    phase_title: str | None = Field(default=None, max_length=80, description="작업: 같이 새로 만드는 단계 이름으로 넣기")
    owner_ids: list[int] | None = Field(default=None, description="작업 담당. 새 작업에서 비우면 담당 미정 (11/21: 반영하는 사람에게 자동 배정 안 함)")


class RevisionApplyRequest(RequestModel):
    changes: list[RevisionApplyChange] = Field(max_length=40)
    draft_id: int | None = None
    draft_version: int | None = None


class RevisionApplyOut(BaseModel):
    created_task_ids: list[int]
    updated_task_ids: list[int]
    deleted_task_ids: list[int]
    created_phase_ids: list[int]
    updated_phase_ids: list[int]
    deleted_phase_ids: list[int]


class MemoryRefreshOut(BaseModel):
    """계획 전 기억 정리 결과 (POST /plan/prepare, 계획 수정·쪼개기 응답의 memory_refresh)."""
    records: bool = Field(description="안 읽은 기록을 읽었나")
    chats: int = Field(description="읽은 채팅 수 (대화 중 이미 적은 건 빼고)")
    changed: bool = Field(description="기억이 바뀌었나 → 'AI 팀원 기억을 먼저 정리했어요' 안내")
    failed: bool = Field(description="AI가 실패함 (계획은 지금 기억으로 이어서)")
    skipped: bool = Field(default=False, description="팀 하루 AI 사용량을 다 써서 정리를 건너뜀")
