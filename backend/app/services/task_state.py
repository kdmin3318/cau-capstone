"""작업 상태 전환과 마감 판정 규칙 (DB 설계서 7장, 10/12 판정 규칙).

여러 API(본문 저장, 링크, 완료하기, 마감 수정)와 1분마다 도는 마감 판정이 같은 규칙을 쓰도록 한곳에 모았습니다.

P0-a에서 쓰는 상태: 시작 전(NOT_STARTED) · 작성 중(DRAFTING) · 제출됨(SUBMITTED) · 미제출(MISSED)
+ 지각(LATE) 표시. 나머지 상태는 AI 판정(P0-b)에서 씁니다.
"""

from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.models import Attachment, Submission, Task, TaskAssignee, TaskFlag, TaskPage, TaskStatusLog
from app.models.codes import (
    DONE_STATUSES,
    DRAFTING,
    LATE,
    MISSED,
    NEEDS_REVISION,
    NOT_STARTED,
    SUBMITTED,
    SUBMITTED_PARTIAL,
)


def set_status(
    db: Session,
    task: Task,
    to_status: str,
    reason: str,
    *,
    changed_by: int | None,
    submission_id: int | None = None,
) -> None:
    """상태를 바꾸고 task_status_logs에 한 줄 남깁니다. 같은 상태면 아무것도 안 함."""
    if task.status == to_status:
        return
    db.add(
        TaskStatusLog(
            task_id=task.id,
            from_status=task.status,
            to_status=to_status,
            reason=reason,
            submission_id=submission_id,
            changed_by=changed_by,
        )
    )
    task.status = to_status


def active_link_ids(db: Session, task_id: int) -> list[int]:
    return list(
        db.scalars(
            select(Attachment.id)
            .where(Attachment.task_id == task_id, Attachment.deleted_at.is_(None))
            .order_by(Attachment.id)
        )
    )


def has_content(db: Session, task: Task) -> bool:
    """내용 있음 = 본문 글자(공백 빼고) 1자 이상 또는 링크 1개 이상."""
    page = db.get(TaskPage, task.id)
    if page is not None and page.content.strip():
        return True
    return bool(active_link_ids(db, task.id))


def has_active_assignee(db: Session, task_id: int) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(TaskAssignee.task_id == task_id, TaskAssignee.status == "ACTIVE")
            )
        )
    )


def make_submission(
    db: Session, task: Task, *, kind: str, submitted_by: int | None, now: datetime, is_late: bool
) -> Submission:
    """그 순간의 본문과 링크를 제출본으로 복사합니다."""
    page = db.get(TaskPage, task.id)
    submission = Submission(
        task_id=task.id,
        submitted_by=submitted_by,
        kind=kind,
        page_version=page.version if page else 0,
        content_snapshot=page.content if page else "",
        attachment_ids=active_link_ids(db, task.id),
        is_late=is_late,
        submitted_at=now,
    )
    db.add(submission)
    db.flush()
    task.last_submitted_at = now
    return submission


def add_late_flag(db: Session, task: Task, *, source_id: int, created_by: int | None) -> None:
    already = db.scalar(
        select(TaskFlag.id).where(
            TaskFlag.task_id == task.id, TaskFlag.type == LATE, TaskFlag.cleared_at.is_(None)
        )
    )
    if already is None:
        db.add(TaskFlag(task_id=task.id, user_id=None, type=LATE, source_id=source_id, created_by=created_by))


def judge_task(db: Session, task: Task, now: datetime) -> bool:
    """마감이 지난 작업을 판정합니다. 판정했으면 True. 호출하는 쪽에서 작업 행을 잠가 두어야 합니다.

    - 이미 제출됨이면 그대로
    - 내용 있음 + 완료하기 안 함 → 자동 제출(AUTO) → 제출됨
    - 내용 없음 → 미제출
    - 끝나면 judged_at 기록 (두 번 판정하지 않음)
    """
    if task.judged_at is not None or task.deleted_at is not None or task.due_at > now:
        return False
    if not has_active_assignee(db, task.id):
        return False

    if task.status in DONE_STATUSES:
        pass
    elif task.status == NEEDS_REVISION:
        set_status(db, task, SUBMITTED_PARTIAL, "DEADLINE_PASSED", changed_by=None)
    elif has_content(db, task):
        sub = make_submission(db, task, kind="AUTO", submitted_by=None, now=now, is_late=False)
        set_status(db, task, SUBMITTED, "AUTO_SUBMITTED", changed_by=None, submission_id=sub.id)
        # AI 판정은 걸어만 두고 1분 판정의 AI 단계에서 확인 (마감 판정이 AI 때문에 늦어지지 않게)
        from app.services import ai_check

        ai_check.queue_judgment(db, task, sub, now)
    else:
        set_status(db, task, MISSED, "DEADLINE_PASSED", changed_by=None)
    task.judged_at = now
    return True


def after_content_change(db: Session, task: Task, *, actor_id: int, now: datetime) -> None:
    """본문이나 링크가 바뀐 뒤 상태를 맞춥니다. 마감 후에는 상태를 바꾸지 않습니다 (판정은 마감 시점 기준)."""
    if now >= task.due_at:
        return
    if task.status == NOT_STARTED and has_content(db, task):
        set_status(db, task, DRAFTING, "DRAFT_SAVED", changed_by=actor_id)
    elif task.status in DONE_STATUSES or task.status == NEEDS_REVISION:
        # 완료한 뒤 마감 전에 다시 고치면 작성 중으로 (US-05 ⑤)
        set_status(db, task, DRAFTING, "EDIT_STARTED", changed_by=actor_id)


def reopen_after_due_extended(db: Session, task: Task, *, actor_id: int) -> None:
    """마감이 미래로 바뀌면 판정을 되돌립니다. 미제출이었으면 내용에 따라 시작 전·작성 중으로."""
    if task.judged_at is None:
        return
    task.judged_at = None
    if task.status == MISSED:
        to = DRAFTING if has_content(db, task) else NOT_STARTED
        set_status(db, task, to, "DUE_CHANGED", changed_by=actor_id)
