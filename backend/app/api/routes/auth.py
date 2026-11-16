from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token
from app.schemas.auth import (
    EmailVerifyConfirm,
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
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.of(user))


@router.post(
    "/signup",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="회원가입 (가입하면 바로 로그인 상태 + 인증 코드 메일 발송)",
    description="가입하면 로그인 토큰을 바로 주고, 이메일로 6자리 인증 코드를 보냅니다. "
    "`user.email_verified`가 false인 동안은 프로젝트를 만들거나 참여하거나 들어갈 수 없어요(403 EMAIL_NOT_VERIFIED). "
    "인증 코드 유효 시간이 지나도록 인증하지 않은 계정의 이메일로는 다시 가입할 수 있어요.",
    responses={409: {"description": "EMAIL_TAKEN: 이미 가입된 이메일"}},
)
def signup(body: SignupRequest, db: DbSession) -> TokenResponse:
    user = auth_service.signup(db, email=body.email, password=body.password, name=body.name, llm_consent=body.llm_consent)
    return _token_response(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="로그인",
    responses={
        401: {"description": "INVALID_CREDENTIALS: 이메일 또는 비밀번호가 맞지 않음"},
        429: {"description": "LOGIN_LOCKED: 5번 연속 틀려서 10분 동안 막힘 (메시지에 남은 분)"},
    },
)
def login(body: LoginRequest, db: DbSession) -> TokenResponse:
    user = auth_service.authenticate(db, email=body.email, password=body.password)
    return _token_response(user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="로그아웃 (모든 기기)",
    description="지금까지 발급한 로그인 토큰을 모두 무효로 만듭니다. 다른 기기에서도 로그아웃돼요. "
    "프론트는 응답과 상관없이 들고 있던 토큰을 지우면 됩니다.",
    responses={401: {"description": "UNAUTHORIZED"}},
)
def logout(user: CurrentUser, db: DbSession) -> None:
    auth_service.logout_everywhere(db, user)


@router.post(
    "/email-verification/confirm",
    response_model=UserOut,
    summary="이메일 인증 (메일로 받은 6자리 코드)",
    description="맞으면 인증된 회원 정보를 돌려줍니다. 이미 인증됐으면 그대로 성공. "
    "5번 틀리면 코드가 만료돼서 다시 받아야 해요.",
    responses={
        400: {"description": "CODE_INVALID: 코드가 틀림(남은 횟수 안내) / CODE_EXPIRED: 만료·5번 틀림 → 다시 받기"},
    },
)
def confirm_email(body: EmailVerifyConfirm, user: CurrentUser, db: DbSession) -> UserOut:
    return UserOut.of(auth_service.confirm_email(db, user, body.code))


@router.post(
    "/email-verification/resend",
    response_model=MessageResponse,
    summary="인증 코드 다시 받기 (60초에 한 번)",
    responses={
        409: {"description": "ALREADY_VERIFIED"},
        429: {"description": "TOO_SOON: 메시지에 남은 초"},
    },
)
def resend_code(user: CurrentUser, db: DbSession) -> MessageResponse:
    auth_service.resend_verification_code(db, user)
    return MessageResponse(message="인증 코드를 보냈어요. 메일함(스팸함 포함)을 확인해 주세요.")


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

