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
    TaskPageRevision,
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


ACTIVITY_TYPES = (
    "TASK_CREATED", "STATUS_CHANGED", "TASK_EDITED", "TASK_DELETED", "BODY_EDITED",
    "COMMENT_ADDED", "COMMENT_EDITED", "COMMENT_DELETED",
    "FILE_UPLOADED", "FILE_DELETED", "LINK_ADDED", "LINK_DELETED", "MEMBER_JOINED", "MEMBER_LEFT",
)

# 작업 수정 기록의 칸 이름 → 화면용 (11/17 인준: 담당자·시작일·마감일·제목·완료 조건의 전/후)
EDIT_FIELD_KEYS = {"TITLE": "title", "DESCRIPTION": "description", "ASSIGNEES": "assignees", "START_DATE": "start_date",
                   "DUE_AT": "due_date", "DELIVERABLE_TYPE": "deliverable_type", "COMPLETION_CRITERIA": "completion_criteria",
                   # 완료 조건 직접 체크 (12/4): from/to = {index, criterion, checked, source}. source는 그때 체크를 정한 쪽(AI/MANUAL/null)
                   "CRITERIA_CHECK": "criteria_check"}


def _preview(text: str | None) -> str:
    t = (text or "").strip().replace("\n", " ")
    return t[:60] + ("…" if len(t) > 60 else "")


def _due_day(value):
    """마감은 '2026-11-20T14:59:59+00:00'(UTC)로 남아 있음 → 화면은 한국 날짜 '2026-11-20'."""
    if not isinstance(value, str) or "T" not in value:
        return value
    from app.core.time import KST

    try:
        return datetime.fromisoformat(value).astimezone(KST).date().isoformat()
    except ValueError:
        return value


def recent_activity(db: Session, ctx: ProjectContext, *, limit: int, before: datetime | None,
                    task_id: int | None = None, types: set[str] | None = None) -> list[Activity]:
    """최근 활동 limit개 (before보다 이전 것). 출처마다 limit개씩 가져와 합친 뒤 자름.

    task_id: 그 작업 활동만 (동민 #33 리뷰: 프로젝트 전체 20개 중에서 고르면 작업 페이지가 '활동 없음'이 됨)
    types: 이 종류만. 거르기를 DB에서 하므로 다른 활동이 많아도 limit개를 채움"""
    team_id = ctx.team.id
    out: list[Activity] = []

    def since(col):
        return [col < before] if before is not None else []

    def want(*kinds: str) -> bool:
        return types is None or any(k in types for k in kinds)

    def of_task(col):
        return [col == task_id] if task_id is not None else []

    tasks_of_team = select(Task.id).where(Task.team_id == team_id)

    for log, task in [] if not want("TASK_CREATED", "STATUS_CHANGED") else db.execute(
        select(TaskStatusLog, Task)
        .join(Task, Task.id == TaskStatusLog.task_id)
        .where(Task.team_id == team_id, *since(TaskStatusLog.created_at), *of_task(Task.id))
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

    for log, task in [] if not want("TASK_EDITED", "TASK_DELETED") else db.execute(
        select(TaskEditLog, Task)
        .join(Task, Task.id == TaskEditLog.task_id)
        .where(Task.team_id == team_id, *since(TaskEditLog.created_at), *of_task(Task.id))
        .order_by(TaskEditLog.created_at.desc(), TaskEditLog.id.desc())
        .limit(limit)
    ).all():
        kind = "TASK_DELETED" if log.field == "DELETED" else "TASK_EDITED"
        if kind == "TASK_DELETED":
            detail = {}
        else:
            old, new = log.old_value, log.new_value
            if log.field == "DUE_AT":
                old, new = _due_day(old), _due_day(new)
            detail = {"field": log.field, "key": EDIT_FIELD_KEYS.get(log.field, log.field.lower()), "from": old, "to": new}
        out.append(Activity(kind, log.created_at, log.edited_by, task, detail))

    for rev, task in [] if not want("BODY_EDITED") else db.execute(
        select(TaskPageRevision, Task)
        .options(defer(TaskPageRevision.content), defer(TaskPageRevision.previous))
        .join(Task, Task.id == TaskPageRevision.task_id)
        .where(Task.team_id == team_id, *since(TaskPageRevision.saved_at), *of_task(Task.id))
        .order_by(TaskPageRevision.saved_at.desc(), TaskPageRevision.id.desc())
        .limit(limit)
    ).all():
        out.append(Activity("BODY_EDITED", rev.saved_at, rev.edited_by, task,
                            {"revision_id": rev.id, "version": rev.page_version, "summary": rev.summary}))

    def comments(col, *where):
        return db.execute(
            select(TaskComment, Task).join(Task, Task.id == TaskComment.task_id)
            .where(Task.team_id == team_id, *where, *since(col), *of_task(Task.id))
            .order_by(col.desc(), TaskComment.id.desc()).limit(limit)
        ).all()

    for c, task in comments(TaskComment.created_at) if want("COMMENT_ADDED") else []:
        # 지운 댓글도 '썼다'는 남기되 내용은 안 보여 줌
        out.append(Activity("COMMENT_ADDED", c.created_at, c.author_id, task,
                            {"comment_id": c.id, "preview": "" if c.deleted_at else _preview(c.body), "deleted": c.deleted_at is not None}))
    for c, task in comments(TaskComment.edited_at, TaskComment.edited_at.is_not(None), TaskComment.deleted_at.is_(None)) \
            if want("COMMENT_EDITED") else []:
        out.append(Activity("COMMENT_EDITED", c.edited_at, c.author_id, task, {"comment_id": c.id, "preview": _preview(c.body)}))
    for c, task in comments(TaskComment.deleted_at, TaskComment.deleted_at.is_not(None)) if want("COMMENT_DELETED") else []:
        out.append(Activity("COMMENT_DELETED", c.deleted_at, c.deleted_by or c.author_id, task, {"comment_id": c.id}))

    def attachments(col, *where):
        return db.execute(
            select(Attachment, Task).options(defer(Attachment.extracted_text))
            .join(Task, Task.id == Attachment.task_id)
            .where(Attachment.task_id.in_(tasks_of_team), *where, *since(col), *of_task(Task.id))
            .order_by(col.desc(), Attachment.id.desc()).limit(limit)
        ).all()

    for a, task in attachments(Attachment.created_at) if want("FILE_UPLOADED", "LINK_ADDED") else []:
        if a.kind == "FILE":
            out.append(Activity("FILE_UPLOADED", a.created_at, a.uploader_id, task, {"name": a.original_name, "file_id": a.id}))
        else:
            out.append(Activity("LINK_ADDED", a.created_at, a.uploader_id, task, {"url": a.url, "title": a.original_name}))
    for a, task in attachments(Attachment.deleted_at, Attachment.deleted_at.is_not(None)) \
            if want("FILE_DELETED", "LINK_DELETED") else []:
        if a.kind == "FILE":
            out.append(Activity("FILE_DELETED", a.deleted_at, a.deleted_by or a.uploader_id, task, {"name": a.original_name}))
        else:
            out.append(Activity("LINK_DELETED", a.deleted_at, a.deleted_by or a.uploader_id, task, {"url": a.url}))

    member_feed = task_id is None  # 들어옴·나감은 작업과 상관없음
    for m in [] if not (member_feed and want("MEMBER_JOINED")) else db.scalars(
        select(TeamMember).where(TeamMember.team_id == team_id, *since(TeamMember.joined_at))
        .order_by(TeamMember.joined_at.desc()).limit(limit)
    ).all():
        out.append(Activity("MEMBER_JOINED", m.joined_at, m.user_id))
    for m in [] if not (member_feed and want("MEMBER_LEFT")) else db.scalars(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.left_at.is_not(None), *since(TeamMember.left_at)
        )
        .order_by(TeamMember.left_at.desc()).limit(limit)
    ).all():
        out.append(Activity("MEMBER_LEFT", m.left_at, m.user_id))

    if types is not None:
        out = [a for a in out if a.type in types]
    out.sort(key=lambda a: a.at, reverse=True)
    return out[:limit]
