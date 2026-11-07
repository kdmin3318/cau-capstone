from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import unauthorized
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User

DbSession = Annotated[Session, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False, description="로그인 응답의 access_token")


def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Authorization: Bearer <토큰> 헤더로 로그인한 회원을 찾습니다."""
    if credentials is None:
        raise unauthorized()
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise unauthorized("로그인이 만료됐어요. 다시 로그인해 주세요.")
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        raise unauthorized("로그인이 만료됐어요. 다시 로그인해 주세요.") from None

    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None or payload.get("ver") != user.token_version:
        raise unauthorized("로그인이 만료됐어요. 다시 로그인해 주세요.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_project(project_id: int, db: DbSession, user: CurrentUser):
    """주소의 project_id로 프로젝트를 찾고, 로그인한 사람이 멤버인지 확인합니다. 아니면 403."""
    from app.services.projects import get_project_context

    return get_project_context(db, project_id=project_id, user=user)
