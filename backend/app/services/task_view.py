"""작업을 API 응답 모양으로 만듭니다. 목록은 작업마다 따로 조회하지 않고 한 번에 모아서 불러옵니다."""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import kst_date
from app.models import Attachment, Task, TaskAssignee, TaskFlag, TaskPage, User
from app.schemas.task import LinkOut, PageOut, PersonRef, Permissions, TaskDetail, TaskSummary
from app.services.projects import ProjectContext
from app.services.tasks import permissions_for


def _people(db: Session, ids: set[int]) -> dict[int, PersonRef]:
    if not ids:
        return {}
    return {u.id: PersonRef(user_id=u.id, name=u.name) for u in db.scalars(select(User).where(User.id.in_(ids)))}


def _assignees(db: Session, task_ids: list[int]) -> dict[int, list[PersonRef]]:
    out: dict[int, list[PersonRef]] = defaultdict(list)
    if not task_ids:
        return out
    rows = db.execute(
        select(TaskAssignee.task_id, User.id, User.name)
        .join(User, User.id == TaskAssignee.user_id)
        .where(TaskAssignee.task_id.in_(task_ids), TaskAssignee.status == "ACTIVE")
        .order_by(TaskAssignee.started_at, TaskAssignee.id)
    )
    for task_id, uid, name in rows:
        out[task_id].append(PersonRef(user_id=uid, name=name))
    return out


def _flags(db: Session, task_ids: list[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = defaultdict(list)
    if not task_ids:
        return out
    for task_id, kind in db.execute(
        select(TaskFlag.task_id, TaskFlag.type)
        .where(TaskFlag.task_id.in_(task_ids), TaskFlag.cleared_at.is_(None))
        .order_by(TaskFlag.id)
    ):
        if kind not in out[task_id]:
            out[task_id].append(kind)
    return out


def summaries(db: Session, tasks: list[Task]) -> list[TaskSummary]:
    ids = [t.id for t in tasks]
    assignees = _assignees(db, ids)
    flags = _flags(db, ids)
    creators = _people(db, {t.created_by for t in tasks})
    return [
        TaskSummary(
            id=t.id,
            title=t.title,
            status=t.status,
            flags=flags.get(t.id, []),
            start_date=t.start_date,
            due_date=kst_date(t.due_at),
            due_at=t.due_at,
            assignees=assignees.get(t.id, []),
            created_by=creators[t.created_by],
            deliverable_type=t.deliverable_type,
            last_submitted_at=t.last_submitted_at,
        )
        for t in tasks
    ]


def detail(db: Session, ctx: ProjectContext, task: Task) -> TaskDetail:
    summary = summaries(db, [task])[0]
    page = db.get(TaskPage, task.id)
    links = list(
        db.scalars(
            select(Attachment)
            .where(Attachment.task_id == task.id, Attachment.deleted_at.is_(None), Attachment.kind == "LINK")
            .order_by(Attachment.id)
        )
    )
    people = _people(db, {link.uploader_id for link in links} | ({page.last_edited_by} if page.last_edited_by else set()))
    perms = permissions_for(ctx, task, [a.user_id for a in summary.assignees])
    return TaskDetail(
        **summary.model_dump(),
        description=task.description,
        completion_criteria=list(task.completion_criteria or []),
        page=page_out(page, people),
        links=[
            LinkOut(id=link.id, url=link.url, title=link.original_name, created_by=people[link.uploader_id], created_at=link.created_at)
            for link in links
        ],
        permissions=Permissions(**perms.__dict__),
        judged_at=task.judged_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def page_out(page: TaskPage, people: dict[int, PersonRef] | None = None, db: Session | None = None) -> PageOut:
    if people is None:
        people = _people(db, {page.last_edited_by} if page.last_edited_by else set())
    return PageOut(
        content=page.content,
        version=page.version,
        last_saved_at=page.last_saved_at,
        last_edited_by=people.get(page.last_edited_by) if page.last_edited_by else None,
    )


def link_out(db: Session, link: Attachment) -> LinkOut:
    who = _people(db, {link.uploader_id})[link.uploader_id]
    return LinkOut(id=link.id, url=link.url, title=link.original_name, created_by=who, created_at=link.created_at)
