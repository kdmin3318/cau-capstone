"""가입·로그인·비밀번호 재설정 로직.

라우터(app/api/routes)는 요청과 응답만 다루고, 실제 규칙은 여기에 모읍니다.
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    burn_password_check,
    hash_password,
    hash_reset_token,
    new_reset_token,
    verify_password,
)
from app.models import PasswordResetToken, User
from app.services.email import send_password_reset_email


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_active_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User).where(
            func.lower(User.email) == normalize_email(email),
            User.deleted_at.is_(None),
        )
    )


def signup(db: Session, *, email: str, password: str, name: str) -> User:
    email = normalize_email(email)
    # 탈퇴한 회원의 이메일은 다시 가입할 수 있습니다 (10/12 회의). 새 계정으로 만들어지고 예전 기록은 그대로 남습니다.
    if get_active_user_by_email(db, email) is not None:
        raise AppError(409, "EMAIL_TAKEN", "이미 가입된 이메일이에요.")

    user = User(email=email, password_hash=hash_password(password), name=name)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # 같은 이메일로 거의 동시에 두 번 가입한 경우
        db.rollback()
        raise AppError(409, "EMAIL_TAKEN", "이미 가입된 이메일이에요.") from None
    db.refresh(user)
    return user


def authenticate(db: Session, *, email: str, password: str) -> User:
    """이메일·비밀번호가 맞으면 회원을, 아니면 INVALID_CREDENTIALS 에러를 냅니다.

    이메일이 없는 경우와 비밀번호가 틀린 경우를 같은 메시지로 응답합니다.
    """
    user = get_active_user_by_email(db, email)
    if user is None:
        burn_password_check(password)
        raise AppError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 맞지 않아요.")
    if not verify_password(password, user.password_hash):
        raise AppError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 맞지 않아요.")
    return user


def request_password_reset(db: Session, *, email: str) -> None:
    """재설정 메일을 보냅니다. 가입 여부와 상관없이 호출한 쪽에는 항상 같은 응답을 줍니다."""
    settings = get_settings()
    user = get_active_user_by_email(db, email)
    if user is None:
        return

    now = datetime.now(UTC)

    # 너무 자주 요청하면 새 메일을 보내지 않습니다 (메일 폭탄 방지).
    recent = db.scalar(
        select(PasswordResetToken.id).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at
            > now - timedelta(seconds=settings.PASSWORD_RESET_RESEND_SECONDS),
        )
    )
    if recent is not None:
        return

    # 아직 쓰지 않은 예전 링크는 무효로 만듭니다. 가장 최근 메일의 링크만 동작합니다.
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw, token_hash = new_reset_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
    )
    db.flush()

    # 메일을 먼저 보내고, 성공했을 때만 저장합니다.
    # 발송이 실패했는데 토큰과 재전송 대기시간이 먼저 저장되면, 다시 요청해도
    # 대기시간에 걸려 메일은 안 가고 "보냈어요"만 받게 됩니다.
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={quote(raw)}"
    try:
        send_password_reset_email(user.email, link, settings.PASSWORD_RESET_EXPIRE_MINUTES)
    except Exception:
        db.rollback()
        raise
    db.commit()


def confirm_password_reset(db: Session, *, token: str, new_password: str) -> None:
    now = datetime.now(UTC)
    reset = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_reset_token(token))
        .with_for_update()
    )
    invalid = AppError(
        400, "RESET_TOKEN_INVALID", "링크가 만료됐거나 이미 사용됐어요. 다시 요청해 주세요."
    )
    if reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise invalid

    user = db.get(User, reset.user_id, with_for_update=True)
    if user is None or user.deleted_at is not None:
        raise invalid

    user.password_hash = hash_password(new_password)
    # 예전에 로그인해 둔 기기는 모두 로그아웃됩니다.
    user.token_version += 1
    reset.used_at = now
    db.commit()
