"""완료 조건 'AI 팀원에게 받기' (11/12). 규칙은 services/criteria_ai.py 맨 위 설명 참고."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.api.routes.projects import Project
from app.schemas.criteria import CriteriaAssistOut, CriteriaAssistRequest
from app.services import criteria_ai

router = APIRouter(prefix="/projects/{project_id}/criteria", tags=["criteria"])


@router.post(
    "/assist",
    response_model=CriteriaAssistOut,
    summary="완료 조건 추천·점검 ('AI 팀원에게 받기')",
    description="조건이 비어 있으면 3~5개 추천, 있으면 한 줄씩 '했다/안 했다로 확인할 수 있는지' 보고 바꿀 문장을 제안해요. "
    "작업은 바꾸지 않아요 (고르는 건 사람). 아직 저장 안 한 작업 추가 창에서도 쓸 수 있어요.",
    responses={
        403: {"description": "CRITERIA_CONSENT_REQUIRED"},
        404: {"description": "TASK_NOT_FOUND (task_id가 이 프로젝트 작업이 아님)"},
        429: {"description": "CRITERIA_DAILY_LIMIT (팀 하루 AI 사용량을 다 씀, 11/20)"},
        502: {"description": "CRITERIA_AI_FAILED (횟수 안 깎임)"},
        503: {"description": "CRITERIA_AI_OFF"},
    },
)
def assist(project_id: int, body: CriteriaAssistRequest, ctx: Project, user: CurrentUser, db: DbSession) -> CriteriaAssistOut:
    return CriteriaAssistOut(**criteria_ai.assist(
        db, ctx, user, title=body.title, description=body.description, criteria=body.criteria, task_id=body.task_id,
    ))
