"""알림·미제출 대응 (11/09). 흐름은 services/notifications.py 맨 위 설명 참고."""

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.routes.projects import Project
from app.models import Task, Team, User
from app.schemas.notification import (
    AttentionOut,
    DismissRequest,
    NotificationOut,
    ProjectBrief,
    ReassignRequest,
    RespondRequest,
    UnreadCount,
)
from app.schemas.project import PersonBrief, TaskBrief
from app.schemas.task import TaskDetail
from app.services import notifications as svc
from app.services import task_view
from app.services import tasks as task_service

router = APIRouter(tags=["notifications"])


def _out(db, rows) -> list[NotificationOut]:
    task_ids = {n.task_id for n in rows if n.task_id}
    team_ids = {n.team_id for n in rows}
    user_ids = {n.actor_id for n in rows if n.actor_id}
    tasks = {t.id: t for t in db.scalars(select(Task).where(Task.id.in_(task_ids)))} if task_ids else {}
    teams = {t.id: t for t in db.scalars(select(Team).where(Team.id.in_(team_ids)))} if team_ids else {}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))} if user_ids else {}
    out = []
    for n in rows:
        task = tasks.get(n.task_id)
        team = teams[n.team_id]
        actor = users.get(n.actor_id)
        alive = task is not None and task.deleted_at is None and team.deleted_at is None
        out.append(
            NotificationOut(
                id=n.id,
                type=n.type,
                message=n.message,
                project=ProjectBrief(id=team.id, name=team.name),
                task=TaskBrief(id=task.id, title=task.title, deleted=task.deleted_at is not None) if task else None,
                actor=PersonBrief.of(actor) if actor else None,
                can_respond=svc.can_respond(db, n, task),
                options=svc.response_options(db, n, task),
                task_ids=list((n.data or {}).get("task_ids") or []),
                response=n.response,
                requested_due_date=n.requested_due_date,
                responded_at=n.responded_at,
                read=n.read_at is not None,
                created_at=n.created_at,
                link_path=f"/projects/{team.id}/tasks/{task.id}" if alive else None,
            )
        )
    return out


@router.get("/notifications", response_model=list[NotificationOut], summary="내 알림 (최신순)")
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    unread_only: bool = False,
) -> list[NotificationOut]:
    return _out(db, svc.list_mine(db, user, limit=limit, unread_only=unread_only))


@router.get("/notifications/unread-count", response_model=UnreadCount, summary="안 읽은 알림 수 (종 아이콘 숫자)")
def unread_count(user: CurrentUser, db: DbSession) -> UnreadCount:
    return UnreadCount(unread=svc.unread_count(db, user))


@router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT, summary="읽음 표시")
def read(notification_id: int, user: CurrentUser, db: DbSession) -> None:
    svc.mark_read(db, user, notification_id)


@router.post("/notifications/read-all", response_model=UnreadCount, summary="모두 읽음 (응답: 남은 안 읽은 수 0)")
def read_all(user: CurrentUser, db: DbSession) -> UnreadCount:
    svc.mark_all_read(db, user)
    return UnreadCount(unread=0)


@router.post(
    "/notifications/{notification_id}/respond",
    response_model=NotificationOut,
    summary="중간 점검·미제출 알림에 답하기 (진행 중 / 도움 요청 / 연장 요청)",
    description="HELP면 조장에게 알림 + 작업에 도움 요청 표시, EXTEND면 원하는 마감일(`requested_due_date`)을 조장에게 알림. "
    "답하면 '응답 없음' 표시가 꺼져요.",
    responses={
        400: {"description": "NOT_RESPONDABLE / DUE_DATE_REQUIRED / DUE_DATE_NOT_LATER / DUE_DATE_PAST / LEADER_SELF_HELP (조장이 담당이면 도움 요청 없음, EXTEND는 바로 바뀜)"},
        404: {"description": "NOTIFICATION_NOT_FOUND"},
        409: {"description": "ALREADY_RESPONDED / NO_LONGER_NEEDED (이미 끝났거나 담당이 바뀜)"},
    },
)
def respond(notification_id: int, body: RespondRequest, user: CurrentUser, db: DbSession) -> NotificationOut:
    n = svc.respond(db, user, notification_id, response=body.response, note=body.note, requested_due_date=body.requested_due_date)
    return _out(db, [n])[0]


@router.post(
    "/projects/{project_id}/tasks/{task_id}/reassign",
    response_model=TaskDetail,
    summary="재배정 (조장): 담당자 한 명을 다른 팀원으로 바꾸기",
    description="원래 담당자에게는 '재배정됨' 기록(지워지지 않음), 새 담당자가 제출하면 '대신 완료' 기록. "
    "둘 다 알림을 받아요. 미제출 작업도 재배정하면 새 담당자가 바로 제출할 수 있어요.",
    responses={
        400: {"description": "SAME_PERSON / NOT_ASSIGNEE / ALREADY_ASSIGNEE"},
        403: {"description": "LEADER_ONLY"},
        404: {"description": "TASK_NOT_FOUND / MEMBER_NOT_FOUND"},
        409: {"description": "ALREADY_SUBMITTED"},
    },
)
def reassign(project_id: int, task_id: int, body: ReassignRequest, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.get_task(db, ctx, task_id, lock=True)
    svc.reassign(db, ctx, task, from_user_id=body.from_user_id, to_user_id=body.to_user_id)
    db.refresh(task)
    return task_view.detail(db, ctx, task)


@router.get(
    "/projects/{project_id}/attention",
    response_model=list[AttentionOut],
    summary="조장이 볼 것 (띠): 24시간 응답 없음 · 도움 요청 · 연장 요청 · 담당자 없음",
    description="조장이 아니면 빈 목록. 재배정·제출·'확인했어요'로 사라져요. 연장 요청은 마감을 그 날짜 이후로 바꾸면 사라져요.",
)
def attention(project_id: int, ctx: Project, db: DbSession) -> list[AttentionOut]:
    if not ctx.is_leader:
        return []
    items = svc.attention(db, ctx)
    ids = {a.user_id for a in items if a.user_id is not None}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    return [
        AttentionOut(
            kind=a.kind,
            task=TaskBrief(id=a.task.id, title=a.task.title, deleted=False),
            user=(PersonBrief.of(users[a.user_id]) if a.user_id in users else PersonBrief(user_id=a.user_id, name="팀원"))
            if a.user_id is not None
            else None,
            since=a.since,
            key=a.key,
            flag_id=a.flag_id,
            requested_due_date=a.requested_due_date,
            note=a.note,
        )
        for a in items
    ]


@router.post(
    "/projects/{project_id}/attention/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="'확인했어요' (조장): 띠의 어느 항목이든 내림 (응답 없음·도움 요청·연장 요청·담당자 없음)",
    responses={403: {"description": "LEADER_ONLY"}, 404: {"description": "ATTENTION_NOT_FOUND / FLAG_NOT_FOUND"}},
)
def dismiss_key(project_id: int, body: DismissRequest, ctx: Project, db: DbSession) -> None:
    svc.dismiss_key(db, ctx, body.key)


@router.post(
    "/projects/{project_id}/attention/extension/approve",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="연장 요청 [승인] (조장): 요청한 날짜로 마감을 바로 바꾸고 요청한 사람에게 알림 (11/21 동민)",
    description="body.key는 띠 항목의 key (EXT:45). 다른 날짜로 하고 싶으면 지금처럼 작업 수정에서 직접 바꾸기. 승인하면 띠에서 내려가요.",
    responses={403: {"description": "LEADER_ONLY"}, 404: {"description": "ATTENTION_NOT_FOUND"},
               409: {"description": "EXTENSION_NOT_NEEDED (이미 그 뒤로 바뀜·끝남) · EXTENSION_DATE_PAST"}},
)
def approve_extension(project_id: int, body: DismissRequest, ctx: Project, user: CurrentUser, db: DbSession) -> None:
    svc.approve_extension(db, ctx, user, body.key)


@router.post(
    "/projects/{project_id}/attention/{flag_id}/dismiss",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="'확인했어요' (조장): 응답 없음·도움 요청 표시를 띠에서 내림",
)
def dismiss(project_id: int, flag_id: int, ctx: Project, db: DbSession) -> None:
    svc.dismiss(db, ctx, flag_id)
