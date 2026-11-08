"""요청 본문 공통 검사."""

from typing import Any

from pydantic import BaseModel, field_validator

NUL_MESSAGE = "보이지 않는 특수 문자가 들어 있어요. 내용을 다시 붙여 넣어 주세요."


def _has_nul(value: Any) -> bool:
    if isinstance(value, str):
        return "\x00" in value
    if isinstance(value, list | tuple):
        return any(_has_nul(v) for v in value)
    return False


class RequestModel(BaseModel):
    """API로 들어오는 요청 본문의 기반 클래스.

    PostgreSQL은 텍스트에 NUL 문자(\\u0000)를 저장하지 못해서, 그대로 두면 저장할 때 500 에러가 납니다.
    모든 칸에서 미리 막아 422(어느 칸인지 포함)로 돌려줍니다.
    """

    @field_validator("*", mode="before")
    @classmethod
    def _reject_nul(cls, v: Any) -> Any:
        if _has_nul(v):
            raise ValueError(NUL_MESSAGE)
        return v
