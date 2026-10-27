from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.time import now_utc
from app.schemas.user import LlmConsentRequest, UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserOut,
    summary="내 정보",
    responses={401: {"description": "UNAUTHORIZED: 로그인 안 함, 만료, 비밀번호 바뀜"}},
)
def read_me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.put(
    "/me/llm-consent",
    response_model=UserOut,
    summary="외부 AI 전송 동의 / 철회",
    description="본문이 외부 AI 서비스로 전송되는 것에 동의합니다 (US-08 ⑤). "
    "작업 담당자 모두가 동의해야 그 작업을 AI로 확인합니다. 철회하면 이후 AI 확인을 건너뜁니다.",
)
def set_llm_consent(body: LlmConsentRequest, user: CurrentUser, db: DbSession) -> UserOut:
    db_user = db.merge(user)
    db_user.llm_consent_at = now_utc() if body.agree else None
    db.commit()
    db.refresh(db_user)
    return UserOut.model_validate(db_user)
