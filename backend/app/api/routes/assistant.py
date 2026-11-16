"""AI 팀원에게 물어보기 (11/10). 흐름·개인정보 규칙은 services/assistant.py 맨 위 설명 참고."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.api.routes.projects import Project
from app.schemas.assistant import AnswerOut, AskRequest, AssistantOverview, MessageOut
from app.services import assistant as svc

router = APIRouter(prefix="/projects/{project_id}/assistant", tags=["assistant"])


def _out(m) -> MessageOut:
    a = {k: v for k, v in (m.answer or {}).items() if k != "context"}
    return MessageOut(id=m.id, question=m.question, answer=AnswerOut(**a), created_at=m.created_at)


@router.get("", response_model=AssistantOverview, summary="채팅 창 열 때: 쓸 수 있는지, 제목 아래 한 줄, 추천 질문")
def overview(project_id: int, ctx: Project, user: CurrentUser, db: DbSession) -> AssistantOverview:
    return AssistantOverview(**svc.overview(db, ctx, user))


@router.post(
    "/ask",
    response_model=MessageOut,
    summary="AI 팀원에게 묻기",
    description="팀 작업·완료 조건·본문·댓글·일정을 보고 답해요. 출처·작업 카드는 DB 값으로, 인용은 원문 확인 후에만.",
    responses={
        403: {"description": "ASSISTANT_CONSENT_REQUIRED (외부 AI 전송 동의 필요)"},
        429: {"description": "ASSISTANT_DAILY_LIMIT"},
        502: {"description": "ASSISTANT_FAILED (AI 호출 실패, 횟수는 안 깎임)"},
        503: {"description": "ASSISTANT_AI_OFF"},
    },
)
def ask(project_id: int, body: AskRequest, ctx: Project, user: CurrentUser, db: DbSession) -> MessageOut:
    return _out(svc.ask(db, ctx, user, body.question))


@router.get("/messages", response_model=list[MessageOut], summary="내 대화 기록 (오래된 것부터, 다시 열 때)")
def messages(
    project_id: int, ctx: Project, user: CurrentUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[MessageOut]:
    return [_out(m) for m in svc.history(db, ctx, user.id, limit) if m.status == "DONE" and m.answer]
