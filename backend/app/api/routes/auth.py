from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    SignupRequest,
    TokenResponse,
)
from app.schemas.user import UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

def _token_response(user) -> TokenResponse:
    token, expires_in = create_access_token(user.id, user.token_version)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="회원가입 (가입하면 바로 로그인 상태)",
    responses={409: {"description": "EMAIL_TAKEN: 이미 가입된 이메일"}},
)
def signup(body: SignupRequest, db: DbSession) -> TokenResponse:
    user = auth_service.signup(db, email=body.email, password=body.password, name=body.name)
    return _token_response(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="로그인",
    responses={401: {"description": "INVALID_CREDENTIALS: 이메일 또는 비밀번호가 맞지 않음"}},
)
def login(body: LoginRequest, db: DbSession) -> TokenResponse:
    user = auth_service.authenticate(db, email=body.email, password=body.password)
    return _token_response(user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="로그아웃",
    description="서버는 토큰을 따로 저장하지 않아서, 프론트가 들고 있던 토큰을 지우면 로그아웃됩니다. "
    "이 API는 토큰이 아직 유효한지만 확인합니다.",
    responses={401: {"description": "UNAUTHORIZED"}},
)
def logout(_: CurrentUser) -> None:
    return None


@router.post(
    "/password-reset/request",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="비밀번호 재설정 메일 요청",
    description="가입되지 않은 이메일이어도 같은 응답을 줍니다 (가입 여부 노출 방지).",
)
def password_reset_request(body: PasswordResetRequest, db: DbSession) -> MessageResponse:
    auth_service.request_password_reset(db, email=body.email)
    return MessageResponse(message="가입된 이메일이면 재설정 링크를 보냈어요. 메일함을 확인해 주세요.")


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="새 비밀번호 설정",
    description="성공하면 예전에 로그인해 둔 기기는 모두 로그아웃됩니다.",
    responses={400: {"description": "RESET_TOKEN_INVALID: 만료됐거나 이미 쓴 링크"}},
)
def password_reset_confirm(body: PasswordResetConfirm, db: DbSession) -> None:
    auth_service.confirm_password_reset(db, token=body.token, new_password=body.new_password)
    return None

