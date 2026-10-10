from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.user import UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserOut,
    summary="내 정보",
    responses={401: {"description": "UNAUTHORIZED: 로그인 안 함, 만료, 비밀번호 바뀜"}},
)
def read_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
