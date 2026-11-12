from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
from app.schemas.task import _clean_criteria


class CriteriaAssistRequest(RequestModel):
    title: str = Field(min_length=1, max_length=100, description="작업명 (작업 추가 창에 적은 그대로)")
    description: str | None = Field(default=None, max_length=2000)
    criteria: list[str] = Field(default_factory=list, description="지금 적힌 조건. 비우면 추천, 있으면 한 줄씩 점검")
    task_id: int | None = Field(default=None, description="이미 있는 작업을 고칠 때 (다른 작업과 겹치는지 볼 때 자기 자신은 뺌)")

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("작업명을 먼저 적어 주세요.")
        return v

    @field_validator("criteria")
    @classmethod
    def _criteria(cls, v: list[str]) -> list[str]:
        return _clean_criteria(v)


class CriterionReview(BaseModel):
    index: int
    text: str
    checkable: bool = Field(description="false면 '이렇게 바꾸면 확인할 수 있어요' 상자를 보여 주기")
    reason: str = Field(description="어려운 이유 한 문장 (checkable이면 빈 문자열)")
    rewrite: list[str] = Field(description="바꿀 조건 1~4개. '바꾸기'를 누르면 이 줄을 이것들로 바꿈")


class CriteriaAssistOut(BaseModel):
    mode: str = Field(description="suggest(비어 있어서 추천) · review(한 줄씩 점검)")
    suggestions: list[str] = Field(description="추천 조건 (suggest일 때 3~5개)")
    reviews: list[CriterionReview] = Field(description="review일 때 조건마다 하나")
    note: str = Field(description="숫자 근거 등 한 줄. 예: '응답 30명은 비슷한 수업 설문 기준이에요. 숫자는 고칠 수 있어요.'")
    remaining_today: int
