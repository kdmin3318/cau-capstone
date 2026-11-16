from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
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


# ---------- 계획 넣기 (#35 InitialPlan 모양 그대로 받음. id·setup 같은 다른 칸은 무시) ----------

class PlanApplyTask(RequestModel):
    title: str = Field(min_length=1, max_length=100)
    due: date = Field(description="마감 날짜")
    start: date | None = Field(default=None, description="시작일. 비우면 오늘 (마감보다 늦으면 마감 날)")
    owner: int | str | None = Field(default=None, description="담당 user_id. ''·null이면 미정 → 넣는 사람이 담당")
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
    name: str = Field(default="", max_length=80)
    tasks: list[PlanApplyTask] = Field(default_factory=list)


class PlanApplyRequest(RequestModel):
    phases: list[PlanApplyPhase] = Field(min_length=1, max_length=10)


class PlanApplyOut(BaseModel):
    created: int
    task_ids: list[int]
