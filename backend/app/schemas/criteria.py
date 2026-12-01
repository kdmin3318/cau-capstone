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
    checked: bool = Field(description="false면 AI가 이 줄을 점검하지 못함 → '점검하지 못했어요' (확인 가능으로 보이면 안 됨)")
    checkable: bool = Field(description="checked이고 false면 '했다/안 했다로 확인하기 어려워요' 상자")
    reason: str = Field(description="어려운 이유·점검 못 한 이유 한 문장 (checkable이면 빈 문자열)")
    rewrite: list[str] = Field(description="바꿀 조건 0~4개. 비어 있으면 '바꾸기' 버튼 숨기기")


class CriteriaAssistOut(BaseModel):
    mode: str = Field(description="suggest(비어 있어서 추천) · review(한 줄씩 점검)")
    suggestions: list[str] = Field(description="추천 조건 (suggest일 때 3~5개)")
    reviews: list[CriterionReview] = Field(description="review일 때 고칠 조건만 (11/21: 확인할 수 있는 조건은 빼서 '그대로 두기'를 안 띄움). "
                                           "AI가 점검을 못 한 줄도 checked=false로 들어감")
    ok_count: int = Field(default=0, description="review일 때 문제없는 조건 수. reviews가 비어 있으면 '조건 n개 모두 확인할 수 있어요'")
    note: str = Field(description="숫자 근거 등 한 줄. 예: '응답 30명은 비슷한 수업 설문 기준이에요. 숫자는 고칠 수 있어요.'")
    remaining_today: int
    ai_usage: dict | None = Field(default=None, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature} (11/20: 횟수 대신 이걸 보여 주기)")
