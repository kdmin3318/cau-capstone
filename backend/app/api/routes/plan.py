"""첫 계획 'AI 팀원에게 첫 계획 받기' (11/15). 규칙은 services/plan_ai.py 맨 위 설명 참고."""

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.api.routes.projects import Project
from app.schemas.plan import PlanApplyOut, PlanApplyRequest, PlanDraftOut, PlanDraftRequest
from app.services import plan_ai

router = APIRouter(prefix="/projects/{project_id}", tags=["plan"])


@router.post(
    "/plan/draft",
    response_model=PlanDraftOut,
    summary="첫 계획 초안 받기 (저장 안 함)",
    description="최종 마감·결과물·팀원 수·일하는 방식과 프로젝트 소개를 보고 큰 단계와 작업을 제안해요. "
    "아무것도 저장하지 않아요. 화면에서 고치고 담당자를 고른 뒤 POST /projects/{id}/initial-plan으로 넣으세요. 팀원 누구나.",
    responses={
        400: {"description": "PLAN_GOAL_REQUIRED · PLAN_DUE_PAST · PLAN_DUE_TOO_FAR"},
        403: {"description": "PLAN_CONSENT_REQUIRED"},
        429: {"description": "PLAN_DAILY_LIMIT ('AI 팀원에게 받기'와 같이 하루 50번)"},
        502: {"description": "PLAN_AI_FAILED"},
        503: {"description": "PLAN_AI_OFF"},
    },
)
def draft(project_id: int, body: PlanDraftRequest, ctx: Project, user: CurrentUser, db: DbSession) -> PlanDraftOut:
    return PlanDraftOut(**plan_ai.draft(
        db, ctx, user, final_due=body.final_due, style=body.style, outputs=body.outputs, team_size=body.team_size,
        goal=body.goal, way=body.way_of_working, note=body.note,
    ))


@router.post(
    "/initial-plan",
    response_model=PlanApplyOut,
    status_code=status.HTTP_201_CREATED,
    summary="계획 넣기 (작업 한 번에 만들기)",
    description="고친 초안의 작업을 한 번에 만들어요. 하나라도 틀리면 아무것도 안 만들어요 "
    "(errors[].field에 phases[i].tasks[j] 위치). 담당 미정은 넣는 사람이 담당. 큰 단계 이름은 아직 저장 안 함. 팀원 누구나.",
    responses={400: {"description": "PLAN_EMPTY · PLAN_TOO_MANY (40개)"}, 422: {"description": "VALIDATION_ERROR"}},
)
def apply(project_id: int, body: PlanApplyRequest, ctx: Project, db: DbSession) -> PlanApplyOut:
    made = plan_ai.apply(db, ctx, body.phases)
    return PlanApplyOut(created=len(made), task_ids=[t.id for t in made])
