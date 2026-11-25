"""첫 계획 'AI 팀원에게 첫 계획 받기' (11/15). 규칙은 services/plan_ai.py 맨 위 설명 참고."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.api.routes.projects import Project
from app.models import User
from app.schemas.plan import (
    MemoryRefreshOut,
    PhaseCreate,
    PhaseOrder,
    PhaseOut,
    PhaseUpdate,
    PlanApplyOut,
    PlanApplyRequest,
    PlanDraftCreate,
    PlanDraftOut,
    PlanDraftRequest,
    PlanDraftSave,
    PlanDraftStored,
    RevisionApplyOut,
    RevisionApplyRequest,
    RevisionDraftOut,
    RevisionRequest,
    SplitOut,
    SplitRequest,
)
from app.schemas.project import PersonBrief
from app.services import phases as phase_service
from app.services import plan_ai, plan_drafts, plan_revise

router = APIRouter(prefix="/projects/{project_id}", tags=["plan"])


@router.post(
    "/plan/draft",
    response_model=PlanDraftOut,
    summary="첫 계획 초안 받기 (초안으로 저장, 작업은 아직 안 만듦)",
    description="최종 마감·결과물·팀원 수·일하는 방식과 프로젝트 소개를 보고 큰 단계와 작업을 제안해요. "
    "초안은 서버에 저장돼서(draft_id) 새로고침해도 GET /plan/drafts/current로 이어서 고칠 수 있어요. "
    "작업은 아직 안 만들어요. 화면에서 고치고 담당자를 고른 뒤 POST /projects/{id}/initial-plan(draft_id 포함)으로 넣으세요. 팀원 누구나.",
    responses={
        400: {"description": "PLAN_GOAL_REQUIRED · PLAN_DUE_PAST · PLAN_DUE_TOO_FAR"},
        403: {"description": "PLAN_CONSENT_REQUIRED · PLAN_DRAFT_OWNED (남이 만든 초안이 열려 있음: 만든 사람·조장만 새로 받기)"},
        409: {"description": "PLAN_DRAFT_IN_USE (다른 팀원이 3분 안에 고침 → 확인 후 force=true)"},
        429: {"description": "PLAN_DAILY_LIMIT ('AI 팀원에게 받기'와 같이 하루 50번)"},
        502: {"description": "PLAN_AI_FAILED"},
        503: {"description": "PLAN_AI_OFF"},
    },
)
def draft(project_id: int, body: PlanDraftRequest, ctx: Project, user: CurrentUser, db: DbSession) -> PlanDraftOut:
    return PlanDraftOut(**plan_ai.draft(
        db, ctx, user, final_due=body.final_due, style=body.style, outputs=body.outputs, team_size=body.team_size,
        goal=body.goal, way=body.way_of_working, note=body.note, force=body.force,
    ))


@router.post(
    "/initial-plan",
    response_model=PlanApplyOut,
    status_code=status.HTTP_201_CREATED,
    summary="계획 넣기 (단계와 작업 한 번에 만들기)",
    description="고친 초안의 큰 단계와 작업을 한 번에 만들어요. 하나라도 틀리면 아무것도 안 만들어요 "
    "(errors[].field에 phases[i].tasks[j] 위치). 담당 미정은 미정 그대로 (11/21 회의, 조장 띠 '담당자 없음'). "
    "이름이 있는 단계는 작업이 없어도 저장 (11/17). draft_id를 주면 그 초안은 '반영됨'이 돼서 두 번 넣을 수 없어요. 팀원 누구나.",
    responses={400: {"description": "PLAN_EMPTY · PLAN_TOO_MANY (40개)"}, 422: {"description": "VALIDATION_ERROR"},
               404: {"description": "PLAN_DRAFT_NOT_FOUND"},
               409: {"description": "PLAN_ALREADY_APPLIED · PLAN_DRAFT_CLOSED · VERSION_CONFLICT"}},
)
def apply(project_id: int, body: PlanApplyRequest, ctx: Project, db: DbSession) -> PlanApplyOut:
    made, phases = plan_ai.apply(db, ctx, body.phases, draft_id=body.draft_id, draft_version=body.draft_version)
    return PlanApplyOut(created=len(made), task_ids=[t.id for t in made], phase_ids=[p.id for p in phases])


# ---------- 초안 저장 (11/17) ----------

def _stored(db: Session, d, ctx) -> PlanDraftStored:
    u = db.get(User, d.updated_by) if d.updated_by else None
    c = db.get(User, d.created_by) if d.created_by else None
    return PlanDraftStored(id=d.id, kind=d.kind, status=d.status, data=d.data, version=d.version,
                           created_by=PersonBrief.of(c) if c else None,
                           updated_by=PersonBrief.of(u) if u else None, updated_at=d.updated_at, applied_at=d.applied_at,
                           can_replace=plan_drafts.can_replace(ctx, d))


@router.get("/plan/drafts/current", response_model=PlanDraftStored, summary="열려 있는 초안 (새로고침 뒤 이어서 고치기)",
            responses={404: {"description": "PLAN_DRAFT_NOT_FOUND"}})
def current_draft(project_id: int, ctx: Project, db: DbSession,
                  kind: Annotated[Literal["INITIAL", "REVISION"], Query()] = "INITIAL") -> PlanDraftStored:
    return _stored(db, plan_drafts.current(db, ctx, kind), ctx)


@router.post("/plan/drafts", response_model=PlanDraftStored, status_code=status.HTTP_201_CREATED,
             summary="초안 직접 만들기 (AI 없이). 앞에 열린 같은 종류 초안은 버림",
             responses={403: {"description": "PLAN_DRAFT_OWNED"}, 409: {"description": "PLAN_DRAFT_IN_USE"}})
def create_draft(project_id: int, body: PlanDraftCreate, ctx: Project, db: DbSession) -> PlanDraftStored:
    return _stored(db, plan_drafts.replace_open(db, ctx, kind=body.kind, data=body.data, force=body.force), ctx)


@router.put("/plan/drafts/{draft_id}", response_model=PlanDraftStored, summary="초안 저장 (자동 저장)",
            responses={404: {"description": "PLAN_DRAFT_NOT_FOUND"},
                       409: {"description": "VERSION_CONFLICT · PLAN_ALREADY_APPLIED · PLAN_DRAFT_CLOSED"}})
def save_draft(project_id: int, draft_id: int, body: PlanDraftSave, ctx: Project, db: DbSession) -> PlanDraftStored:
    return _stored(db, plan_drafts.save(db, ctx, draft_id, body.data, body.base_version), ctx)


@router.delete("/plan/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="초안 버리기 (만든 사람·조장만)",
               responses={403: {"description": "PLAN_DRAFT_OWNED"},
                          409: {"description": "PLAN_ALREADY_APPLIED · PLAN_DRAFT_IN_USE (확인 후 ?force=true)"}})
def discard_draft(project_id: int, draft_id: int, ctx: Project, db: DbSession,
                  force: Annotated[bool, Query()] = False) -> Response:
    plan_drafts.discard(db, ctx, draft_id, force=force)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- 큰 단계 (11/17) ----------

def _phase_out(x: dict) -> PhaseOut:
    p = x["phase"]
    return PhaseOut(id=p.id, title=p.title, description=p.description, start_date=p.start_date, end_date=p.end_date,
                    position=p.position, task_count=x.get("task_count", 0), done_count=x.get("done_count", 0),
                    current=x.get("current", False))


@router.get("/phases", response_model=list[PhaseOut], summary="큰 단계 목록 (팀 홈 단계 흐름, 순서대로)")
def list_phases(project_id: int, ctx: Project, db: DbSession) -> list[PhaseOut]:
    return [_phase_out(x) for x in phase_service.list_with_progress(db, ctx)]


def _one(db: Session, ctx, phase_id: int) -> PhaseOut:
    return _phase_out(next(x for x in phase_service.list_with_progress(db, ctx) if x["phase"].id == phase_id))


@router.post("/phases", response_model=PhaseOut, status_code=status.HTTP_201_CREATED, summary="단계 추가 (팀원 누구나)",
             responses={400: {"description": "PHASE_TOO_MANY"}, 422: {"description": "VALIDATION_ERROR"}})
def create_phase(project_id: int, body: PhaseCreate, ctx: Project, db: DbSession) -> PhaseOut:
    return _one(db, ctx, phase_service.create(db, ctx, body).id)


@router.put("/phases/order", status_code=status.HTTP_204_NO_CONTENT, summary="단계 순서 바꾸기")
def reorder_phases(project_id: int, body: PhaseOrder, ctx: Project, db: DbSession) -> Response:
    phase_service.reorder(db, ctx, body.ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/phases/{phase_id}", response_model=PhaseOut, summary="단계 고치기 (바꿀 칸만)",
              responses={404: {"description": "PHASE_NOT_FOUND"}})
def update_phase(project_id: int, phase_id: int, body: PhaseUpdate, ctx: Project, db: DbSession) -> PhaseOut:
    return _one(db, ctx, phase_service.update(db, ctx, phase_id, body).id)


@router.delete("/phases/{phase_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="단계 지우기 (작업은 남고 단계에서만 빠짐)", responses={404: {"description": "PHASE_NOT_FOUND"}})
def delete_phase(project_id: int, phase_id: int, ctx: Project, db: DbSession) -> Response:
    phase_service.delete(db, ctx, phase_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/phases/split",
    response_model=SplitOut,
    summary="[AI로 작업 쪼개기] 큰 단계 하나를 독립 작업 여러 개로 (저장 안 함)",
    description="저장된 단계(phase_id)나 아직 초안인 단계(title·start_date·end_date)를 보내면 작업 2~6개를 제안해요. "
    "작업마다 설명·기간·완료 조건. 담당은 화면에서 골라 POST tasks(phase_id 포함)로 넣으세요. "
    "하루 횟수는 계획 받기·조건 추천과 같이 셈.",
    responses={400: {"description": "PHASE_REQUIRED · PHASE_DATES"}, 403: {"description": "PLAN_CONSENT_REQUIRED"},
               404: {"description": "PHASE_NOT_FOUND"}, 429: {"description": "PLAN_DAILY_LIMIT"},
               502: {"description": "PLAN_AI_FAILED"}, 503: {"description": "PLAN_AI_OFF"}},
)
def split_phase(project_id: int, body: SplitRequest, ctx: Project, user: CurrentUser, db: DbSession) -> SplitOut:
    return SplitOut(**plan_ai.split_phase(db, ctx, user, phase_id=body.phase_id, title=body.title,
                                          description=body.description, start_date=body.start_date,
                                          end_date=body.end_date, hint=body.hint))



# ---------- 대화 후 계획 수정 초안 (11/17) ----------

@router.post(
    "/plan/prepare",
    response_model=MemoryRefreshOut,
    summary="계획 수정·작업 쪼개기 전 1단계: AI 팀원 기억 정리 (11/20 동민: 진행 단계 보여 주기)",
    description="안 읽은 기록과 기억에 안 들어간 채팅을 먼저 기억에 반영해요. 화면은 이걸 먼저 부르는 동안 '1/2 AI 팀원 기억 정리 중', "
    "끝나면 POST /plan/revise(또는 /phases/split)를 부르면서 '2/2 계획 만드는 중'을 보여 주면 돼요. "
    "안 불러도 계획 수정이 알아서 정리하지만 단계가 안 보여요. 새 기록·채팅이 없으면 AI를 안 불러서 바로 끝나요. "
    "실패하거나(failed) 팀 사용량을 다 썼으면(skipped) 그냥 다음 단계로 가면 돼요.",
    responses={403: {"description": "PLAN_CONSENT_REQUIRED"}},
)
def prepare(project_id: int, ctx: Project, user: CurrentUser, db: DbSession) -> MemoryRefreshOut:
    from app.core.errors import AppError
    from app.services.memory import refresh_before_plan

    if user.llm_consent_at is None:
        raise AppError(403, "PLAN_CONSENT_REQUIRED", "AI 팀원에게 받으려면 외부 AI 전송에 동의해 주세요.")
    return MemoryRefreshOut(**refresh_before_plan(db, ctx))


@router.post(
    "/plan/revise",
    response_model=RevisionDraftOut,
    summary="계획 수정 초안 받기 (바뀐 상황 → 추가·변경·삭제 제안, 초안으로 저장)",
    description="지금 큰 단계·작업과 AI 팀원 기억, (선택) 채팅 대화를 보고 고칠 것을 제안해요. 아무것도 바꾸지 않아요. "
    "화면에서 고친 뒤 POST /plan/revise/apply로 한 번에 반영. 하루 횟수는 계획 받기와 같이 셈.",
    responses={403: {"description": "PLAN_CONSENT_REQUIRED · PLAN_DRAFT_OWNED (남이 받은 수정안이 열려 있음)"},
               404: {"description": "MESSAGE_NOT_FOUND"},
               409: {"description": "PLAN_DRAFT_IN_USE (다른 팀원이 3분 안에 고침 → 확인 후 force=true)"},
               429: {"description": "PLAN_DAILY_LIMIT"}, 502: {"description": "PLAN_AI_FAILED"},
               503: {"description": "PLAN_AI_OFF"}},
)
def revise(project_id: int, body: RevisionRequest, ctx: Project, user: CurrentUser, db: DbSession) -> RevisionDraftOut:
    return RevisionDraftOut(**plan_revise.propose(db, ctx, user, request=body.request, message_id=body.message_id,
                                                    force=body.force))


@router.post(
    "/plan/revise/apply",
    response_model=RevisionApplyOut,
    summary="계획 수정 반영 (한 번에)",
    description="고친 변경 목록을 한 번에 반영해요. 하나라도 틀리면 아무것도 안 바뀌어요 (errors[].field에 changes[i]). "
    "권한은 평소와 같아요 (마감은 조장만, 작업 삭제는 조장·만든 사람). draft_id를 주면 그 초안은 '반영됨'.",
    responses={400: {"description": "PLAN_EMPTY · PLAN_TOO_MANY"}, 403: {"description": "권한 없음"},
               404: {"description": "TASK_NOT_FOUND · PHASE_NOT_FOUND · PLAN_DRAFT_NOT_FOUND"},
               409: {"description": "PLAN_ALREADY_APPLIED · PLAN_DRAFT_CLOSED · VERSION_CONFLICT"},
               422: {"description": "VALIDATION_ERROR"}},
)
def apply_revision(project_id: int, body: RevisionApplyRequest, ctx: Project, db: DbSession) -> RevisionApplyOut:
    return RevisionApplyOut(**plan_revise.apply(db, ctx, body.changes, draft_id=body.draft_id,
                                                draft_version=body.draft_version))
