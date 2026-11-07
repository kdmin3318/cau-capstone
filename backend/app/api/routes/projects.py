from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentUser, DbSession, get_project
from app.schemas.project import (
    JoinRequest,
    JoinResponse,
    MemberOut,
    ProjectCreate,
    ProjectDetail,
    ProjectSummary,
    Progress,
)
from app.services import projects as project_service
from app.services.projects import ProjectContext

router = APIRouter(prefix="/projects", tags=["projects"])

Project = Annotated[ProjectContext, Depends(get_project)]

_member_errors = {
    403: {"description": "NOT_PROJECT_MEMBER: 이 프로젝트 멤버가 아님"},
    404: {"description": "PROJECT_NOT_FOUND"},
}


def _summary(ctx: ProjectContext, count: int) -> ProjectSummary:
    return ProjectSummary(
        id=ctx.team.id,
        name=ctx.team.name,
        description=ctx.team.description,
        my_role=ctx.member.role,
        member_count=count,
        created_at=ctx.team.created_at,
    )


def _detail(db, ctx: ProjectContext) -> ProjectDetail:
    members = project_service.list_members(db, ctx.team.id)
    done, total = project_service.progress(db, ctx.team.id)
    return ProjectDetail(
        **_summary(ctx, len(members)).model_dump(),
        # 초대는 조장만 (10/7 흐름도). 팀원에게는 코드를 보여주지 않음
        invite_code=ctx.team.invite_code if ctx.is_leader else None,
        members=[MemberOut(user_id=u.id, name=u.name, role=m.role) for m, u in members],
        progress=Progress(done=done, total=total, percent=round(done * 100 / total) if total else 0),
    )


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED, summary="프로젝트 만들기")
def create_project(body: ProjectCreate, db: DbSession, user: CurrentUser) -> ProjectDetail:
    ctx = project_service.create_project(db, user=user, name=body.name, description=body.description)
    return _detail(db, ctx)


@router.get("", response_model=list[ProjectSummary], summary="내 프로젝트 목록 (최근 들어간 순)")
def list_projects(db: DbSession, user: CurrentUser) -> list[ProjectSummary]:
    return [_summary(ProjectContext(t, m), c) for t, m, c in project_service.list_projects(db, user=user)]


@router.post(
    "/join",
    response_model=JoinResponse,
    summary="초대 코드로 참여 (이미 멤버면 그대로)",
    responses={404: {"description": "INVITE_CODE_INVALID: 없는 코드"}},
)
def join_project(body: JoinRequest, db: DbSession, user: CurrentUser) -> JoinResponse:
    ctx, joined = project_service.join_project(db, user=user, invite_code=body.invite_code)
    return JoinResponse(project=_summary(ctx, project_service.member_count(db, ctx.team.id)), joined=joined)


@router.get("/{project_id}", response_model=ProjectDetail, summary="팀 홈: 프로젝트 정보·멤버·진행률", responses=_member_errors)
def read_project(ctx: Project, db: DbSession) -> ProjectDetail:
    return _detail(db, ctx)
