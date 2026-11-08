"""팀 단위로 모아 보기: 팀 파일 목록, 최근 활동.

최근 활동은 따로 쌓는 표 없이, 이미 남기고 있는 기록들을 시간순으로 합쳐서 보여 줌
(작업 상태 기록, 작업 수정 기록, 댓글, 파일·링크, 멤버 들어옴·나감).
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.models import (
    Attachment,
    Task,
    TaskComment,
    TaskEditLog,
    TaskStatusLog,
    TeamMember,
    User,
)
from app.services.projects import ProjectContext


def team_files(db: Session, ctx: ProjectContext) -> list[tuple[Attachment, Task, User]]:
    """지금 남아 있는 작업의 파일만 (지운 파일·지운 작업 제외), 최근 올린 순."""
    return [
        tuple(r)
        for r in db.execute(
            select(Attachment, Task, User)
            .options(defer(Attachment.extracted_text))
            .join(Task, Task.id == Attachment.task_id)
            .join(User, User.id == Attachment.uploader_id)
            .where(
                Task.team_id == ctx.team.id,
                Task.deleted_at.is_(None),
                Attachment.kind == "FILE",
                Attachment.deleted_at.is_(None),
            )
            .order_by(Attachment.created_at.desc(), Attachment.id.desc())
        ).all()
    ]


@dataclass
class Activity:
    type: str
    at: datetime
    actor_id: int | None = None
    task: Task | None = None
    detail: dict = field(default_factory=dict)


def recent_activity(db: Session, ctx: ProjectContext, *, limit: int, before: datetime | None) -> list[Activity]:
    """최근 활동 limit개 (before보다 이전 것). 출처마다 limit개씩 가져와 합친 뒤 자름."""
    team_id = ctx.team.id
    out: list[Activity] = []

    def since(col):
        return [col < before] if before is not None else []

    tasks_of_team = select(Task.id).where(Task.team_id == team_id)

    for log, task in db.execute(
        select(TaskStatusLog, Task)
        .join(Task, Task.id == TaskStatusLog.task_id)
        .where(Task.team_id == team_id, *since(TaskStatusLog.created_at))
        .order_by(TaskStatusLog.created_at.desc(), TaskStatusLog.id.desc())
        .limit(limit)
    ).all():
        if log.reason == "CREATED":
            out.append(Activity("TASK_CREATED", log.created_at, log.changed_by, task))
        else:
            out.append(
                Activity(
                    "STATUS_CHANGED",
                    log.created_at,
                    log.changed_by,
                    task,
                    {"from": log.from_status, "to": log.to_status, "reason": log.reason},
                )
            )

    for log, task in db.execute(
        select(TaskEditLog, Task)
        .join(Task, Task.id == TaskEditLog.task_id)
        .where(Task.team_id == team_id, *since(TaskEditLog.created_at))
        .order_by(TaskEditLog.created_at.desc(), TaskEditLog.id.desc())
        .limit(limit)
    ).all():
        kind = "TASK_DELETED" if log.field == "DELETED" else "TASK_EDITED"
        detail = {} if kind == "TASK_DELETED" else {"field": log.field}
        out.append(Activity(kind, log.created_at, log.edited_by, task, detail))

    for c, task in db.execute(
        select(TaskComment, Task)
        .join(Task, Task.id == TaskComment.task_id)
        .where(Task.team_id == team_id, TaskComment.deleted_at.is_(None), *since(TaskComment.created_at))
        .order_by(TaskComment.created_at.desc(), TaskComment.id.desc())
        .limit(limit)
    ).all():
        preview = c.body.strip().replace("\n", " ")
        out.append(
            Activity("COMMENT_ADDED", c.created_at, c.author_id, task, {"preview": preview[:60] + ("…" if len(preview) > 60 else "")})
        )

    for a, task in db.execute(
        select(Attachment, Task)
        .options(defer(Attachment.extracted_text))
        .join(Task, Task.id == Attachment.task_id)
        .where(Attachment.task_id.in_(tasks_of_team), *since(Attachment.created_at))
        .order_by(Attachment.created_at.desc(), Attachment.id.desc())
        .limit(limit)
    ).all():
        if a.kind == "FILE":
            out.append(Activity("FILE_UPLOADED", a.created_at, a.uploader_id, task, {"name": a.original_name}))
        else:
            out.append(Activity("LINK_ADDED", a.created_at, a.uploader_id, task, {"url": a.url}))

    for m in db.scalars(
        select(TeamMember).where(TeamMember.team_id == team_id, *since(TeamMember.joined_at))
        .order_by(TeamMember.joined_at.desc()).limit(limit)
    ).all():
        out.append(Activity("MEMBER_JOINED", m.joined_at, m.user_id))
    for m in db.scalars(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.left_at.is_not(None), *since(TeamMember.left_at)
        )
        .order_by(TeamMember.left_at.desc()).limit(limit)
    ).all():
        out.append(Activity("MEMBER_LEFT", m.left_at, m.user_id))

    out.sort(key=lambda a: a.at, reverse=True)
    return out[:limit]
