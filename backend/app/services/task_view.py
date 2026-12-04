"""작업을 API 응답 모양으로 만듭니다. 목록은 작업마다 따로 조회하지 않고 한 번에 모아서 불러옵니다."""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from app.core.time import kst_date
from app.models import Attachment, Task, TaskAssignee, TaskFlag, TaskPage, User
from app.core.config import get_settings
from app.schemas.task import (
    CriterionCheckOut,
    AiAvailability,
    AiCheckOut,
    AiItemOut,
    FileOut,
    LinkOut,
    PageOut,
    PersonRef,
    Permissions,
    TaskDetail,
    TaskSummary,
)
from app.services import ai_check, comments, criteria_checks
from app.services.projects import ProjectContext
from app.services.tasks import permissions_for


def _people(db: Session, ids: set[int]) -> dict[int, PersonRef]:
    if not ids:
        return {}
    return {u.id: PersonRef(user_id=u.id, name=u.name, withdrawn=u.deleted_at is not None) for u in db.scalars(select(User).where(User.id.in_(ids)))}


def _assignees(db: Session, task_ids: list[int]) -> dict[int, list[PersonRef]]:
    out: dict[int, list[PersonRef]] = defaultdict(list)
    if not task_ids:
        return out
    rows = db.execute(
        select(TaskAssignee.task_id, User.id, User.name, User.deleted_at)
        .join(User, User.id == TaskAssignee.user_id)
        .where(TaskAssignee.task_id.in_(task_ids), TaskAssignee.status == "ACTIVE")
        .order_by(TaskAssignee.started_at, TaskAssignee.id)
    )
    for task_id, uid, name, deleted_at in rows:
        out[task_id].append(PersonRef(user_id=uid, name=name, withdrawn=deleted_at is not None))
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
    comment_counts = comments.counts(db, ids)
    from app.services import ai_deliverable

    ai = ai_deliverable.enrich(db, {t.id: t.ai_assignment for t in tasks if t.ai_assignment})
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
            unassigned=not assignees.get(t.id) and t.ai_assignment is None,
            created_by=creators[t.created_by],
            deliverable_type=t.deliverable_type,
            last_submitted_at=t.last_submitted_at,
            comment_count=comment_counts.get(t.id, 0),
            phase_id=t.phase_id,
            ai_assignment=ai.get(t.id),
        )
        for t in tasks
    ]


def detail(db: Session, ctx: ProjectContext, task: Task) -> TaskDetail:
    summary = summaries(db, [task])[0]
    page = db.get(TaskPage, task.id)
    attachments = list(
        db.scalars(
            select(Attachment)
            .options(defer(Attachment.extracted_text))  # 화면엔 필요 없음 (파일마다 최대 5만 자)
            .where(Attachment.task_id == task.id, Attachment.deleted_at.is_(None))
            .order_by(Attachment.id)
        )
    )
    links = [a for a in attachments if a.kind == "LINK"]
    files = [a for a in attachments if a.kind == "FILE"]
    people = _people(
        db, {a.uploader_id for a in attachments} | ({page.last_edited_by} if page.last_edited_by else set())
    )
    perms = permissions_for(ctx, task, [a.user_id for a in summary.assignees])
    assignee_ids = [a.user_id for a in summary.assignees]
    return TaskDetail(
        **summary.model_dump(),
        description=task.description,
        completion_criteria=list(task.completion_criteria or []),
        page=page_out(page, people),
        links=[
            LinkOut(id=link.id, url=link.url, title=link.original_name, created_by=people[link.uploader_id], created_at=link.created_at)
            for link in links
        ],
        files=[file_out(f, people) for f in files],
        permissions=Permissions(**perms.__dict__),
        judged_at=task.judged_at,
        ai=ai_availability(db, task, assignee_ids, _has_text(page.content, files)),
        ai_check=ai_check_out(db, task) if ctx.member.user_id in set(assignee_ids) else None,
        criteria_checks=(
            [CriterionCheckOut(**{k: r[k] for k in ("index", "criterion", "checked", "state", "source")})
             for r in criteria_checks.states(db, task)]
            if ctx.member.user_id in set(assignee_ids) else None
        ),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _has_text(page_content: str, files: list[Attachment]) -> str:
    """AI 확인 가능 여부만 볼 때: 뽑은 글을 불러오지 않고 '읽을 글이 있는지'만 (unavailable_reason은 비었는지만 봄)."""
    has = bool(page_content.strip()) or any(f.extract_status == "READABLE" for f in files)
    return "있음" if has else ""


def file_out(f: Attachment, people: dict[int, PersonRef] | None = None, db: Session | None = None) -> FileOut:
    if people is None:
        people = _people(db, {f.uploader_id})
    note = None
    if f.extract_status == "UNREADABLE":
        note = f.extract_note or "이 형식은 아직 AI가 내용을 읽지 못해요."
    elif f.extract_status == "FAILED":
        note = (f.extract_note or "파일 내용을 읽지 못했어요.") + " AI 확인에서 빠져요."
    return FileOut(
        id=f.id,
        name=f.original_name or "",
        size_bytes=f.size_bytes or 0,
        mime_type=f.mime_type or "application/octet-stream",
        readable=f.extract_status == "READABLE",
        read_note=note,
        created_by=people[f.uploader_id],
        created_at=f.created_at,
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


def ai_availability(db: Session, task: Task, assignee_ids: list[int], content: str) -> AiAvailability:
    used = ai_check.calls_today(db, task.id)
    limit = get_settings().LLM_DAILY_LIMIT_PER_TASK
    reason = ai_check.unavailable_reason(db, task, assignee_ids, content)
    if reason is None and used >= limit:
        reason = "DAILY_LIMIT"
    return AiAvailability(
        available=reason is None,
        reason=reason,
        message=ai_check.UNAVAILABLE_MESSAGES.get(reason) if reason else None,
        used_today=used,
        daily_limit=limit,
    )


def evaluation_out(db: Session, task: Task, ev) -> AiCheckOut:
    return AiCheckOut(
        id=ev.id,
        purpose=ev.purpose,
        status=ev.status,
        result=ev.result,
        items=[
            AiItemOut(
                index=it.criterion_index,
                criterion=it.criterion_text,
                verdict=it.verdict,
                quote=it.quote,
                quote_verified=it.quote_verified,
                feedback=it.feedback,
            )
            for it in ai_check.items_of(db, ev.id)
        ],
        criteria_changed=list(ev.criteria_snapshot) != list(task.completion_criteria or []),
        requested_at=ev.requested_at,
        completed_at=ev.completed_at,
    )


def ai_check_out(db: Session, task: Task) -> AiCheckOut | None:
    ev = ai_check.latest_check(db, task.id)
    return evaluation_out(db, task, ev) if ev else None
