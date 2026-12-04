"""작업 추가·조회·수정·삭제, 본문 저장, 링크, 완료하기.

권한 (10/12 C 작업 목록)
- 보기·목록: 프로젝트 멤버 누구나
- 작업 정보 수정: 조장, 만든 사람, 담당자 / 마감 수정: 조장만
- 삭제: 조장, 만든 사람 (실제로 지우지 않고 deleted_at만 표시)
- 본문·링크·완료하기: TASK_BODY_EDITORS 설정 (기본: 담당자만)
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, field_error, forbidden
from app.core.time import KST, due_at_from_date, kst_date, now_utc, today_kst
from app.models import Attachment, Task, TaskAssignee, TaskEditLog, TaskPage, TaskPageRevision, TaskStatusLog, TeamMember, User
from app.models.codes import DONE_STATUSES, NEEDS_REVISION, NOT_STARTED, SUBMITTED, SUBMITTED_PARTIAL
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import ai_check, task_state
from app.services.projects import ProjectContext

MAX_LINKS_PER_TASK = 30
MAX_LIST_RANGE_DAYS = 400


@dataclass
class TaskPermissions:
    can_edit: bool
    can_edit_due: bool
    can_delete: bool
    can_edit_body: bool
    can_submit: bool


# ---------- 공통 ----------

def get_task(db: Session, ctx: ProjectContext, task_id: int, *, lock: bool = False) -> Task:
    stmt = select(Task).where(Task.id == task_id, Task.team_id == ctx.team.id, Task.deleted_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    task = db.scalar(stmt)
    if task is None:
        raise AppError(404, "TASK_NOT_FOUND", "작업을 찾을 수 없어요.")
    return task


def lock_and_judge(db: Session, ctx: ProjectContext, task_id: int, now: datetime) -> Task:
    """작업 행을 잠그고, 마감이 지났는데 판정 전이면 먼저 판정해서 저장합니다.

    판정은 마감 시점 내용 기준이라, 마감 뒤에 들어온 수정보다 먼저 처리해야 합니다.
    판정을 먼저 저장해 두면 뒤에서 권한·버전 에러가 나도 판정 결과는 남습니다.
    """
    task = get_task(db, ctx, task_id, lock=True)
    if task_state.judge_task(db, task, now):
        db.commit()
        task = get_task(db, ctx, task_id, lock=True)
    return task


def active_assignee_ids(db: Session, task_id: int) -> list[int]:
    return list(
        db.scalars(
            select(TaskAssignee.user_id)
            .where(TaskAssignee.task_id == task_id, TaskAssignee.status == "ACTIVE")
            .order_by(TaskAssignee.started_at, TaskAssignee.id)
        )
    )


def permissions_for(ctx: ProjectContext, task: Task, assignee_ids: list[int]) -> TaskPermissions:
    me = ctx.member.user_id
    is_assignee = me in assignee_ids
    is_creator = task.created_by == me
    if get_settings().TASK_BODY_EDITORS == "members":
        can_body = True
    else:
        can_body = is_assignee
    return TaskPermissions(
        can_edit=ctx.is_leader or is_creator or is_assignee,
        can_edit_due=ctx.is_leader,
        can_delete=ctx.is_leader or is_creator,
        can_edit_body=can_body,
        can_submit=can_body,
    )


def _check_assignees_are_members(db: Session, team_id: int, user_ids: list[int]) -> None:
    found = set(
        db.scalars(
            select(TeamMember.user_id).where(
                TeamMember.team_id == team_id,
                TeamMember.user_id.in_(user_ids),
                TeamMember.left_at.is_(None),
            )
        )
    )
    if found != set(user_ids):
        raise field_error("assignee_ids", "프로젝트 멤버만 담당자로 지정할 수 있어요.")


def _check_phase(db: Session, team_id: int, phase_id: int | None) -> None:
    if phase_id is None:
        return
    from app.models import ProjectPhase

    ok = db.scalar(select(ProjectPhase.id).where(ProjectPhase.id == phase_id, ProjectPhase.team_id == team_id,
                                                 ProjectPhase.deleted_at.is_(None)))
    if ok is None:
        raise field_error("phase_id", "이 프로젝트의 단계를 골라 주세요.")


def _check_dates(start: date, due: date) -> None:
    if due < start:
        raise field_error("due_date", "마감일은 시작일보다 빠를 수 없어요.")


def _check_due_not_past(due: date, now: datetime) -> None:
    if due < today_kst(now):
        raise field_error("due_date", "마감일은 오늘이거나 그 뒤여야 해요.")


def _log_edit(db: Session, task: Task, field: str, old, new, *, by: int) -> None:
    db.add(TaskEditLog(task_id=task.id, field=field, old_value=old, new_value=new, edited_by=by))


# ---------- 추가 ----------

def create_task(db: Session, ctx: ProjectContext, data: TaskCreate, *, commit: bool = True,
                assignee_ids: list[int] | None = None) -> Task:
    """commit=False: 여러 개를 한 번에 넣을 때 (계획 넣기). 부른 쪽이 commit.
    assignee_ids: 계획 넣기·계획 수정에서만. []이면 담당 '미정'으로 만듦 (11/21 회의: 넣은 사람에게 자동 배정하지 않음).
    화면에서 직접 만드는 작업은 지금처럼 1명 이상 (TaskCreate 검사)."""
    now = now_utc()
    owners = list(data.assignee_ids) if assignee_ids is None else list(dict.fromkeys(assignee_ids))
    start = data.start_date or today_kst(now)
    _check_dates(start, data.due_date)
    _check_due_not_past(data.due_date, now)
    _check_assignees_are_members(db, ctx.team.id, owners)
    _check_phase(db, ctx.team.id, data.phase_id)
    ai_assignment = None
    if data.ai_assignment is not None:  # AI 팀원에게 맡기기 (11/17): 자료가 이 프로젝트 것인지 보고 제목을 붙여 저장
        from app.services import ai_deliverable

        ai_assignment = ai_deliverable.normalize(db, ctx, data.ai_assignment, task_id=None)

    me = ctx.member.user_id
    task = Task(
        team_id=ctx.team.id,
        title=data.title,
        description=data.description,
        deliverable_type=data.deliverable_type,
        completion_criteria=data.completion_criteria,
        start_date=start,
        due_at=due_at_from_date(data.due_date),
        status=NOT_STARTED,
        created_by=me,
        phase_id=data.phase_id,
        ai_assignment=ai_assignment,
    )
    db.add(task)
    db.flush()
    # 처음 상태도 기록으로 남김 (from_status 없음)
    db.add(TaskStatusLog(task_id=task.id, from_status=None, to_status=NOT_STARTED, reason="CREATED", changed_by=me))
    for uid in owners:
        db.add(TaskAssignee(task_id=task.id, team_id=ctx.team.id, user_id=uid, assigned_by=me, start_reason="INITIAL"))
    db.add(TaskPage(task_id=task.id, content=""))
    from app.services.notifications import queue_assignment

    queue_assignment(db, actor_id=me, task=task, added=owners, removed=[])  # 11/21: 담당 지정 알림
    if commit:
        db.commit()
        db.refresh(task)
    else:
        db.flush()
    return task


# ---------- 목록 ----------

def list_tasks(db: Session, ctx: ProjectContext, *, date_from: date | None, date_to: date | None) -> list[Task]:
    """보이는 기간(date_from~date_to)에 걸친 작업. 기간을 안 주면 전체."""
    if date_from and date_to:
        if date_to < date_from:
            raise field_error("to", "끝 날짜는 시작 날짜보다 빠를 수 없어요.")
        if (date_to - date_from).days > MAX_LIST_RANGE_DAYS:
            raise field_error("to", f"한 번에 {MAX_LIST_RANGE_DAYS}일까지 볼 수 있어요.")
    stmt = select(Task).where(Task.team_id == ctx.team.id, Task.deleted_at.is_(None))
    if date_from:
        # 마감 날짜가 보이는 기간 첫날 이후인 작업
        stmt = stmt.where(Task.due_at >= datetime.combine(date_from, time.min, tzinfo=KST))
    if date_to:
        stmt = stmt.where(Task.start_date <= date_to)
    return list(db.scalars(stmt.order_by(Task.due_at, Task.id)))


# ---------- 수정 ----------

def update_task(db: Session, ctx: ProjectContext, task_id: int, data: TaskUpdate, *, commit: bool = True) -> Task:
    """commit=False: 여러 개를 한 번에 바꿀 때 (계획 수정 반영). 부른 쪽이 commit."""
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)

    assignees = active_assignee_ids(db, task.id)
    perms = permissions_for(ctx, task, assignees)
    if not perms.can_edit:
        raise forbidden("이 작업을 수정할 권한이 없어요.")

    fields = data.model_fields_set
    me = ctx.member.user_id
    old_due = kst_date(task.due_at)
    new_start = data.start_date if "start_date" in fields else task.start_date
    new_due = data.due_date if "due_date" in fields else old_due

    if new_due != old_due:
        if not perms.can_edit_due:
            raise forbidden("마감은 조장만 바꿀 수 있어요.")
        _check_due_not_past(new_due, now)
    _check_dates(new_start, new_due)

    if "phase_id" in fields and data.phase_id != task.phase_id:
        _check_phase(db, ctx.team.id, data.phase_id)
        task.phase_id = data.phase_id
    if "title" in fields and data.title != task.title:
        _log_edit(db, task, "TITLE", task.title, data.title, by=me)
        task.title = data.title
    if "description" in fields and data.description != task.description:
        _log_edit(db, task, "DESCRIPTION", task.description, data.description, by=me)
        task.description = data.description
    if "deliverable_type" in fields and data.deliverable_type != task.deliverable_type:
        _log_edit(db, task, "DELIVERABLE_TYPE", task.deliverable_type, data.deliverable_type, by=me)
        task.deliverable_type = data.deliverable_type
    if "completion_criteria" in fields and data.completion_criteria != task.completion_criteria:
        _log_edit(db, task, "COMPLETION_CRITERIA", task.completion_criteria, data.completion_criteria, by=me)
        task.completion_criteria = data.completion_criteria
    if new_start != task.start_date:
        _log_edit(db, task, "START_DATE", task.start_date.isoformat(), new_start.isoformat(), by=me)
        task.start_date = new_start
    if new_due != old_due:
        _log_edit(db, task, "DUE_AT", old_due.isoformat(), new_due.isoformat(), by=me)
        task.due_at = due_at_from_date(new_due)
        if task.due_at > now:
            task_state.reopen_after_due_extended(db, task, actor_id=me)

    if "ai_assignment" in fields and data.ai_assignment is not None:
        if task.ai_assignment is None:
            raise field_error("ai_assignment", "사람이 맡은 작업은 AI 팀원에게 넘길 수 없어요. 새 작업으로 만들어 주세요.")
        from app.services import ai_deliverable

        task.ai_assignment = ai_deliverable.normalize(db, ctx, data.ai_assignment, task_id=task.id)

    if "assignee_ids" in fields and set(data.assignee_ids) != set(assignees):
        if task.ai_assignment is not None:
            raise field_error("assignee_ids", "AI 팀원은 혼자 맡아요. 사람 담당자와 같이 고를 수 없어요.")
        if not data.assignee_ids:
            raise field_error("assignee_ids", "담당자를 1명 이상 골라 주세요.")
        _check_assignees_are_members(db, ctx.team.id, data.assignee_ids)
        _replace_assignees(db, task, ctx, assignees, data.assignee_ids, now=now, by=me)

    if not commit:
        db.flush()
        return task
    db.commit()
    db.refresh(task)
    return task


def _replace_assignees(
    db: Session, task: Task, ctx: ProjectContext, old: list[int], new: list[int], *, now: datetime, by: int
) -> None:
    removed = [u for u in old if u not in new]
    added = [u for u in new if u not in old]
    for row in db.scalars(
        select(TaskAssignee).where(
            TaskAssignee.task_id == task.id, TaskAssignee.status == "ACTIVE", TaskAssignee.user_id.in_(removed)
        )
    ):
        row.status = "ENDED"
        row.ended_at = now
        row.end_reason = "REMOVED"
    for uid in added:
        db.add(TaskAssignee(task_id=task.id, team_id=ctx.team.id, user_id=uid, assigned_by=by, start_reason="ADDED"))
    _log_edit(db, task, "ASSIGNEES", sorted(old), sorted(new), by=by)
    from app.services.notifications import queue_assignment

    queue_assignment(db, actor_id=by, task=task, added=added, removed=removed)  # 11/21: 담당 지정 알림


# ---------- 삭제 ----------

def delete_task(db: Session, ctx: ProjectContext, task_id: int, *, commit: bool = True) -> None:
    task = get_task(db, ctx, task_id, lock=True)
    perms = permissions_for(ctx, task, active_assignee_ids(db, task.id))
    if not perms.can_delete:
        raise forbidden("작업은 조장이나 만든 사람만 삭제할 수 있어요.")
    task.deleted_at = now_utc()
    _log_edit(db, task, "DELETED", task.title, None, by=ctx.member.user_id)
    if commit:
        db.commit()
    else:
        db.flush()


# ---------- 본문 ----------

def _require_body_permission(db: Session, ctx: ProjectContext, task: Task, message: str) -> None:
    if not permissions_for(ctx, task, active_assignee_ids(db, task.id)).can_edit_body:
        raise forbidden(message)


def save_page(db: Session, ctx: ProjectContext, task_id: int, *, content: str, base_version: int | None) -> tuple[TaskPage, Task]:
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 본문을 고칠 수 있어요.")

    page = db.scalar(select(TaskPage).where(TaskPage.task_id == task.id).with_for_update())
    if base_version is not None and base_version != page.version:
        raise AppError(
            409,
            "VERSION_CONFLICT",
            "다른 사람이 먼저 저장했어요. 최신 내용을 불러온 뒤 다시 저장해 주세요.",
        )
    if content != page.content:
        _keep_revision(db, task.id, page.content, content, page.version + 1, ctx.member.user_id, now)
        page.content = content
        page.version += 1
        page.last_saved_at = now
        page.last_edited_by = ctx.member.user_id
        db.flush()
        task_state.after_content_change(db, task, actor_id=ctx.member.user_id, now=now)
    db.commit()
    db.refresh(page)
    db.refresh(task)
    return page, task


REVISION_MERGE = timedelta(minutes=10)


def body_diff_summary(old: str, new: str) -> str:
    """'3줄 추가, 1줄 지움' (최근 활동·버전 목록에 보여 줄 수정 요약)."""
    import difflib

    added = removed = 0
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("+ ") and line[2:].strip():
            added += 1
        elif line.startswith("- ") and line[2:].strip():
            removed += 1
    parts = [f"{added}줄 추가" if added else "", f"{removed}줄 지움" if removed else ""]
    return ", ".join(p for p in parts if p) or "띄어쓰기·줄바꿈 정리"


def _keep_revision(db: Session, task_id: int, old: str, new: str, version: int, by: int, now: datetime) -> None:
    """본문 버전 남기기. 자동 저장이라 같은 사람이 10분 안에 이어서 저장하면 마지막 버전에 합침."""
    last = db.scalar(select(TaskPageRevision).where(TaskPageRevision.task_id == task_id)
                     .order_by(TaskPageRevision.id.desc()).limit(1))
    if last is not None and last.edited_by == by and now - last.saved_at < REVISION_MERGE and last.content == old:
        last.content, last.page_version, last.saved_at = new, version, now
        last.summary = body_diff_summary(last.previous, new)[:100]
        return
    db.add(TaskPageRevision(task_id=task_id, page_version=version, content=new, previous=old, edited_by=by,
                            summary=body_diff_summary(old, new)[:100], started_at=now, saved_at=now))


def _rev_dict(db: Session, r: TaskPageRevision, *, full: bool = False) -> dict:
    from app.schemas.task import PersonRef

    u = db.get(User, r.edited_by)
    d = {"id": r.id, "version": r.page_version, "summary": r.summary, "started_at": r.started_at, "saved_at": r.saved_at,
         "edited_by": PersonRef(user_id=u.id, name=u.name, withdrawn=u.deleted_at is not None)}
    if full:
        d |= {"content": r.content, "previous": r.previous}
    return d


def page_revisions(db: Session, ctx: ProjectContext, task_id: int, *, limit: int) -> list[dict]:
    get_task(db, ctx, task_id)
    rows = db.scalars(select(TaskPageRevision).where(TaskPageRevision.task_id == task_id)
                      .order_by(TaskPageRevision.id.desc()).limit(limit))
    return [_rev_dict(db, r) for r in rows]


def page_revision(db: Session, ctx: ProjectContext, task_id: int, revision_id: int) -> dict:
    get_task(db, ctx, task_id)
    r = db.scalar(select(TaskPageRevision).where(TaskPageRevision.task_id == task_id, TaskPageRevision.id == revision_id))
    if r is None:
        raise AppError(404, "REVISION_NOT_FOUND", "그 버전을 찾을 수 없어요.")
    return _rev_dict(db, r, full=True)


# ---------- 링크 ----------

def add_link(db: Session, ctx: ProjectContext, task_id: int, *, url: str, title: str | None) -> Attachment:
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 링크를 붙일 수 있어요.")
    if len(task_state.active_link_ids(db, task.id)) >= MAX_LINKS_PER_TASK:
        raise field_error("url", f"링크는 작업 하나에 {MAX_LINKS_PER_TASK}개까지 붙일 수 있어요.")
    link = Attachment(task_id=task.id, uploader_id=ctx.member.user_id, kind="LINK", url=url, original_name=title)
    db.add(link)
    db.flush()
    task_state.after_content_change(db, task, actor_id=ctx.member.user_id, now=now)
    db.commit()
    db.refresh(link)
    return link


def delete_link(db: Session, ctx: ProjectContext, task_id: int, link_id: int) -> None:
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 링크를 지울 수 있어요.")
    link = db.scalar(
        select(Attachment).where(
            Attachment.id == link_id,
            Attachment.task_id == task.id,
            Attachment.kind == "LINK",
            Attachment.deleted_at.is_(None),
        )
    )
    if link is None:
        raise AppError(404, "LINK_NOT_FOUND", "링크를 찾을 수 없어요.")
    link.deleted_at = now
    link.deleted_by = ctx.member.user_id
    db.flush()
    task_state.after_content_change(db, task, actor_id=ctx.member.user_id, now=now)
    db.commit()


# ---------- 완료하기 ----------

def submit_task(db: Session, ctx: ProjectContext, task_id: int) -> Task:
    """그 순간의 본문과 링크를 제출본에 복사하고 제출됨으로. 마감이 지났으면 지각 표시."""
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 완료할 수 있어요.")

    if task.status in DONE_STATUSES:
        raise AppError(409, "ALREADY_SUBMITTED", "이미 제출된 작업이에요.")
    if not task_state.has_content(db, task):
        raise AppError(400, "NO_CONTENT", "내용을 쓰거나 링크를 붙인 뒤에 완료할 수 있어요.")

    me = ctx.member.user_id
    is_late = now > task.due_at
    sub = task_state.make_submission(db, task, kind="MANUAL", submitted_by=me, now=now, is_late=is_late)
    task_state.set_status(db, task, SUBMITTED, "SUBMITTED", changed_by=me, submission_id=sub.id)
    if is_late:
        task_state.add_late_flag(db, task, source_id=sub.id, created_by=me)
        if task.judged_at is None:
            task.judged_at = now
    # 재배정받은 사람이 제출하면 '대신 완료' 기록, 내 도움 요청·응답 없음 표시는 정리
    from app.services.notifications import mark_covered_on_submit

    mark_covered_on_submit(db, task, me)
    # 조건이 맞으면 AI 판정을 걸어 두고, 이 요청 안에서 바로 확인 (늦거나 실패하면 '제출됨' 그대로)
    ev = ai_check.queue_judgment(db, task, sub, now)
    db.commit()
    if ev is not None and ev.status == "PENDING":
        ai_check.run_judgment_now(db, ev.id)
    db.refresh(task)
    return task


def set_criterion_check(db: Session, ctx: ProjectContext, task_id: int, index: int, *, criterion: str, checked: bool) -> Task:
    """완료 조건 하나를 직접 체크·해제 (담당자). 제출한 뒤면 체크로 상태가 바뀜 (criteria_checks 설명)."""
    from app.services import criteria_checks

    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 체크할 수 있어요.")
    criteria_checks.set_check(db, task, index=index, criterion=criterion, checked=checked,
                              user_id=ctx.member.user_id, now=now)
    db.commit()
    db.refresh(task)
    return task


def finish_as_is(db: Session, ctx: ProjectContext, task_id: int) -> Task:
    """보완 필요에서 '이대로 마치기' → 제출됨(일부 미충족) (US-09 ②)."""
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 마칠 수 있어요.")
    if task.status != NEEDS_REVISION:
        raise AppError(409, "NOT_NEEDS_REVISION", "보완 필요 상태일 때만 이대로 마칠 수 있어요.")
    me = ctx.member.user_id
    is_late = now > task.due_at
    sub = task_state.make_submission(db, task, kind="AS_IS", submitted_by=me, now=now, is_late=is_late)
    task_state.set_status(db, task, SUBMITTED_PARTIAL, "SUBMITTED_AS_IS", changed_by=me, submission_id=sub.id)
    if is_late:
        task_state.add_late_flag(db, task, source_id=sub.id, created_by=me)
    db.commit()
    db.refresh(task)
    return task


def ai_preview(db: Session, ctx: ProjectContext, task_id: int):
    """AI로 미리 확인. 담당자만, 상태는 그대로 (설계서 7.4)."""
    task = get_task(db, ctx, task_id)
    assignees = active_assignee_ids(db, task.id)
    if not permissions_for(ctx, task, assignees).can_submit:
        raise forbidden("담당자만 AI로 미리 확인할 수 있어요.")
    return ai_check.preview(db, task, ctx.member.user_id, assignees)


def users_by_id(db: Session, ids: set[int]) -> dict[int, User]:
    if not ids:
        return {}
    return {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))}
