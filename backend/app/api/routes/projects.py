from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, get_project
from app.core.errors import AppError
from app.models import Task
from app.schemas.project import (
    ActivityOut,
    InviteCodeOut,
    JoinRequest,
    JoinResponse,
    LeaderTransferRequest,
    MemberOut,
    MemberRemoved,
    PersonBrief,
    Progress,
    ProjectCreate,
    ProjectDeleteRequest,
    ProjectDetail,
    ProjectSummary,
    ProjectUpdate,
    TaskBrief,
    TeamFileOut,
)
from app.services import projects as project_service
from app.services import team_admin, team_feed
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
        members=[
            MemberOut(user_id=u.id, name=u.name, role=m.role, contact_hours=u.contact_hours, bio=u.bio)
            for m, u in members
        ],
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


@router.get("/{project_id}/ai-usage", summary="팀 오늘 AI 사용량 (모든 AI 기능 공용, 11/20 동민)",
            description="채팅·계획·작업 쪼개기·계획 수정·조건 추천·기억 반영·결과물을 통틀어 팀 하루(한국 시간) 토큰. "
            "화면에는 횟수 대신 사용량 막대로. 마감 판정은 세지 않아요. 다 쓰면 각 기능이 429를 돌려줘요.",
            responses=_member_errors)
def ai_usage(ctx: Project, db: DbSession) -> dict:
    from app.services import ai_budget

    return ai_budget.usage(db, ctx.team.id)


# ---------- 팀 관리 (조장) ----------

_leader_errors = {**_member_errors, 403: {"description": "LEADER_ONLY: 조장만 / NOT_PROJECT_MEMBER"}}


@router.patch(
    "/{project_id}",
    response_model=ProjectDetail,
    summary="프로젝트 이름·소개 수정 (조장, 바꿀 칸만)",
    responses=_leader_errors,
)
def update_project(body: ProjectUpdate, ctx: Project, db: DbSession) -> ProjectDetail:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)
    if "description" in changes:
        changes["description"] = changes["description"] or None
    team_admin.update_project(db, ctx, **changes)
    return _detail(db, ctx)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="프로젝트 삭제 (조장, 이름 확인)",
    description="실수 방지로 `confirm_name`에 프로젝트 이름을 그대로 보내야 해요. 팀원 모두 더 이상 들어올 수 없어요.",
    responses={**_leader_errors, 400: {"description": "CONFIRM_NAME_MISMATCH"}},
)
def delete_project(body: ProjectDeleteRequest, ctx: Project, db: DbSession) -> None:
    team_admin.delete_project(db, ctx, confirm_name=body.confirm_name)


@router.post(
    "/{project_id}/invite-code",
    response_model=InviteCodeOut,
    summary="초대 코드 새로 만들기 (조장, 예전 코드는 바로 무효)",
    responses=_leader_errors,
)
def regenerate_invite_code(ctx: Project, db: DbSession) -> InviteCodeOut:
    return InviteCodeOut(invite_code=team_admin.regenerate_invite_code(db, ctx))


@router.post(
    "/{project_id}/leader",
    response_model=ProjectDetail,
    summary="조장 넘기기 (조장)",
    description="나는 팀원이 되고 고른 사람이 조장이 돼요.",
    responses={**_leader_errors, 404: {"description": "MEMBER_NOT_FOUND / PROJECT_NOT_FOUND"}, 400: {"description": "ALREADY_LEADER"}},
)
def transfer_leader(body: LeaderTransferRequest, ctx: Project, db: DbSession) -> ProjectDetail:
    team_admin.transfer_leader(db, ctx, body.user_id)
    db.refresh(ctx.member)
    return _detail(db, ctx)


@router.delete(
    "/{project_id}/members/{user_id}",
    response_model=MemberRemoved,
    summary="팀원 내보내기 (조장)",
    description="그 팀원이 맡던 **끝나지 않은** 작업에서 담당이 빠져요(끝난 작업의 기록은 남음). "
    "다시 못 들어오게 하려면 초대 코드도 새로 만드세요.",
    responses={**_leader_errors, 404: {"description": "MEMBER_NOT_FOUND"}, 400: {"description": "CANNOT_REMOVE_SELF"}},
)
def remove_member(user_id: int, ctx: Project, db: DbSession) -> MemberRemoved:
    return MemberRemoved(released_task_count=team_admin.remove_member(db, ctx, user_id))


@router.post(
    "/{project_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="프로젝트 나가기",
    description="맡던 끝나지 않은 작업에서 담당이 빠져요. 조장은 다른 팀원이 있으면 조장을 먼저 넘겨야 해요. "
    "마지막 한 명이 나가면 프로젝트도 삭제돼요. 초대 코드로 다시 들어올 수 있어요.",
    responses={**_member_errors, 409: {"description": "LEADER_MUST_TRANSFER"}},
)
def leave_project(ctx: Project, db: DbSession) -> None:
    team_admin.leave_project(db, ctx)


# ---------- 팀 단위로 모아 보기 ----------

def _people(db, ids: set[int]) -> dict[int, PersonBrief]:
    from app.models import User

    if not ids:
        return {}
    from sqlalchemy import select

    return {u.id: PersonBrief.of(u) for u in db.scalars(select(User).where(User.id.in_(ids)))}


def _task_brief(t) -> TaskBrief | None:
    return TaskBrief(id=t.id, title=t.title, deleted=t.deleted_at is not None) if t is not None else None


@router.get(
    "/{project_id}/files",
    response_model=list[TeamFileOut],
    summary="팀 파일 목록 (모든 작업의 파일, 최근 올린 순)",
    responses=_member_errors,
)
def list_team_files(ctx: Project, db: DbSession) -> list[TeamFileOut]:
    return [
        TeamFileOut(
            id=a.id,
            task=_task_brief(t),
            name=a.original_name or "",
            size_bytes=a.size_bytes or 0,
            mime_type=a.mime_type or "application/octet-stream",
            readable=a.extract_status == "READABLE",
            created_by=PersonBrief.of(u),
            created_at=a.created_at,
            download_path=f"/projects/{ctx.team.id}/tasks/{t.id}/files/{a.id}/download",
        )
        for a, t, u in team_feed.team_files(db, ctx)
    ]


@router.get(
    "/{project_id}/activity",
    response_model=list[ActivityOut],
    summary="최근 활동 (최신순)",
    description="작업 추가·상태 변경·수정(전/후)·삭제, 본문 수정(요약·버전), 댓글·파일·링크 추가/수정/삭제, "
    "멤버 들어옴·나감을 시간순으로. "
    "더 보기는 마지막 항목의 `at`을 `before`로 보내기. "
    "`task_id`면 그 작업 활동만(작업 페이지 '최근 활동'), `type`은 여러 번 보내면 그 종류들만 (예: `?type=COMMENT_ADDED&type=FILE_UPLOADED`).",
    responses={**_member_errors, 404: {"description": "TASK_NOT_FOUND (task_id가 이 프로젝트 작업이 아님)"},
               422: {"description": "모르는 type"}},
)
def recent_activity(
    ctx: Project,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before: Annotated[datetime | None, Query(description="이 시각보다 이전 활동만 (더 보기)")] = None,
    task_id: Annotated[int | None, Query(description="이 작업의 활동만 (지운 작업도 가능)")] = None,
    type: Annotated[list[str] | None, Query(description="이 종류만 (여러 번 가능)")] = None,
) -> list[ActivityOut]:
    if task_id is not None and db.scalar(select(Task.id).where(Task.id == task_id, Task.team_id == ctx.team.id)) is None:
        raise AppError(404, "TASK_NOT_FOUND", "작업을 찾을 수 없어요.")
    types = set(type) if type else None
    if types and not types <= set(team_feed.ACTIVITY_TYPES):
        raise AppError(422, "INVALID_ACTIVITY_TYPE", f"type은 {', '.join(team_feed.ACTIVITY_TYPES)} 중에서 골라 주세요.")
    items = team_feed.recent_activity(db, ctx, limit=limit, before=before, task_id=task_id, types=types)
    assignee_ids = {uid for a in items if a.detail.get("field") == "ASSIGNEES"
                    for uid in (a.detail.get("from") or []) + (a.detail.get("to") or []) if isinstance(uid, int)}
    people = _people(db, {a.actor_id for a in items if a.actor_id is not None} | assignee_ids)
    for a in items:  # 담당자 변경은 '누구 → 누구'로 바로 보여 줄 수 있게 이름까지 (11/16 회의)
        if a.detail.get("field") == "ASSIGNEES":
            for side in ("from", "to"):
                a.detail[f"{side}_people"] = [people[u].model_dump() for u in (a.detail.get(side) or []) if u in people]
    return [
        ActivityOut(
            type=a.type,
            at=a.at,
            actor=people.get(a.actor_id) if a.actor_id is not None else None,
            task=_task_brief(a.task),
            detail=a.detail,
        )
        for a in items
    ]
