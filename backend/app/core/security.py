"""비밀번호 해시와 로그인 토큰(JWT)."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"

# bcrypt는 72바이트까지만 읽습니다. 그보다 긴 비밀번호는 스키마에서 막습니다.
BCRYPT_MAX_BYTES = 72

# 없는 이메일로 로그인할 때도 비밀번호 확인과 같은 시간이 걸리게 하려고 쓰는 가짜 해시.
# (응답 시간 차이로 가입된 이메일인지 알아내는 것을 막음)
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password-for-timing", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def new_verification_code() -> str:
    """6자리 숫자 인증 코드."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_verification_code(user_id: int, code: str) -> str:
    """코드는 6자리라 그냥 해시하면 쉽게 되돌릴 수 있어서, 서버 비밀 키와 회원 id를 섞어서 해시."""
    import hmac

    key = get_settings().SECRET_KEY.encode()
    return hmac.new(key, f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def burn_password_check(password: str) -> None:
    """가입되지 않은 이메일일 때 시간을 맞추기 위해 한 번 확인만 하고 버립니다."""
    verify_password(password, _DUMMY_HASH)


def create_access_token(user_id: int, token_version: int) -> tuple[str, int]:
    """로그인 토큰과 유효 시간(초)을 돌려줍니다."""
    settings = get_settings()
    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> dict | None:
    """올바른 토큰이면 내용을, 아니면 None을 돌려줍니다."""
    try:
        payload = jwt.decode(
            token,
            get_settings().SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload


def new_reset_token() -> tuple[str, str]:
    """(링크에 넣을 토큰 원문, DB에 저장할 SHA-256 해시)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_reset_token(raw)


def hash_reset_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
