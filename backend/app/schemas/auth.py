from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import BCRYPT_MAX_BYTES
from app.schemas.common import RequestModel
from app.schemas.user import UserOut

PASSWORD_MIN_LENGTH = 8


def _check_password(v: str) -> str:
    if len(v) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"비밀번호는 {PASSWORD_MIN_LENGTH}자 이상이어야 해요.")
    if len(v.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("비밀번호가 너무 길어요. (영문 기준 72자 이하)")
    if v.strip() != v:
        raise ValueError("비밀번호 앞뒤에 공백을 넣을 수 없어요.")
    return v


class SignupRequest(RequestModel):
    email: EmailStr
    password: str
    name: str = Field(min_length=1, max_length=50)
    llm_consent: bool = Field(
        default=False,
        description="외부 AI 전송 동의 (가입 화면에서 필수로 받음). true면 가입과 함께 저장 → 따로 /users/me/llm-consent를 부르지 않아도 됨 (#33)",
    )

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        return _check_password(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("이름을 입력해 주세요.")
        return v


class LoginRequest(RequestModel):
    email: EmailStr
    # 로그인은 예전 규칙으로 만든 비밀번호도 받아야 하니 길이 검사를 하지 않습니다.
    password: str = Field(min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class PasswordResetRequest(RequestModel):
    email: EmailStr


class PasswordResetConfirm(RequestModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _password(cls, v: str) -> str:
        return _check_password(v)


class EmailVerifyConfirm(RequestModel):
    code: str = Field(pattern=r"^\s*\d{6}\s*$", description="메일로 받은 6자리 숫자")


class MessageResponse(BaseModel):
    message: str
