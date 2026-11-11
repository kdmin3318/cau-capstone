from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import RequestModel


class UserOut(BaseModel):
    """화면에 내려주는 회원 정보. 비밀번호 해시 같은 값은 넣지 않습니다."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    email_verified: bool = False
    contact_hours: str | None = None
    bio: str | None = None
    llm_consent_at: datetime | None = None
    created_at: datetime
    completed_task_count: int | None = Field(
        default=None, description="프로필의 '완료한 작업' 수. GET/PATCH /users/me에서만 채움"
    )

    @classmethod
    def of(cls, user, *, completed_task_count: int | None = None) -> "UserOut":
        out = cls.model_validate(user)
        out.email_verified = user.email_verified_at is not None
        out.completed_task_count = completed_task_count
        return out


class LlmConsentRequest(RequestModel):
    agree: bool


class ProfileUpdate(RequestModel):
    """바꿀 칸만 보내기. 연락 가능 시간·한 줄 소개는 빈 문자열을 보내면 지워짐."""

    name: str | None = Field(default=None, min_length=1, max_length=50)
    contact_hours: str | None = Field(default=None, max_length=50, description="예: 평일 10:00 - 22:00")
    bio: str | None = Field(default=None, max_length=200, description="한 줄 소개")

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("이름을 입력해 주세요.")
        return v

    @field_validator("contact_hours", "bio")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return v.strip() if v is not None else v


class PasswordChange(RequestModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _password(cls, v: str) -> str:
        from app.schemas.auth import _check_password

        return _check_password(v)


class WithdrawRequest(RequestModel):
    password: str = Field(min_length=1, max_length=200)
