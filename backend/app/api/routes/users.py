from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.time import now_utc
from app.schemas.auth import TokenResponse
from app.schemas.user import (
    LlmConsentRequest,
    PasswordChange,
    ProfileUpdate,
    UserOut,
    WithdrawRequest,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserOut,
    summary="내 정보",
    responses={401: {"description": "UNAUTHORIZED: 로그인 안 함, 만료, 비밀번호 바뀜"}},
)
def read_me(user: CurrentUser, db: DbSession) -> UserOut:
    return UserOut.of(user, completed_task_count=auth_service.completed_task_count(db, user.id))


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
    if body.agree:  # 동의 안 해서 팀 메모가 건너뛴 내 기록은 다시 읽게 (11/16 회의)
        from app.services.memory import requeue_after_consent

        requeue_after_consent(db, db_user.id)
    db.commit()
    db.refresh(db_user)
    return UserOut.of(db_user)


@router.patch(
    "/me",
    response_model=UserOut,
    summary="내 프로필 수정 (이름·연락 가능 시간·한 줄 소개, 바꿀 칸만)",
    description="보낸 칸만 바뀝니다. `contact_hours`·`bio`에 빈 문자열을 보내면 지워져요. 이메일은 바꿀 수 없어요.",
)
def update_me(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> UserOut:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)  # 이름은 지울 수 없음 (null은 '안 바꿈'으로)
    updated = auth_service.update_profile(db, user, **changes)
    return UserOut.of(updated, completed_task_count=auth_service.completed_task_count(db, user.id))


@router.put(
    "/me/password",
    response_model=TokenResponse,
    summary="비밀번호 바꾸기 (로그인 상태)",
    description="지금 비밀번호가 맞으면 바꾸고 **새 토큰**을 돌려줍니다. 프론트는 새 토큰으로 바꿔 끼우세요. "
    "다른 기기는 로그아웃돼요.",
    responses={400: {"description": "WRONG_PASSWORD: 지금 비밀번호가 틀림"}},
)
def change_password(body: PasswordChange, user: CurrentUser, db: DbSession) -> TokenResponse:
    from app.api.routes.auth import _token_response

    updated = auth_service.change_password(
        db, user, current_password=body.current_password, new_password=body.new_password
    )
    return _token_response(updated)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="회원 탈퇴 (비밀번호 확인)",
    description="모든 프로젝트에서 나가고 로그인할 수 없게 됩니다. 작업·댓글·제출 기록은 팀에 남아요. "
    "같은 이메일로 다시 가입할 수 있어요(새 계정). 혼자 쓰던 프로젝트는 같이 삭제돼요.",
    responses={
        400: {"description": "WRONG_PASSWORD"},
        409: {"description": "LEADER_MUST_TRANSFER: 다른 팀원이 있는 프로젝트의 조장 → 조장을 먼저 넘기기"},
    },
)
def withdraw(body: WithdrawRequest, user: CurrentUser, db: DbSession) -> None:
    auth_service.withdraw(db, user, password=body.password)
