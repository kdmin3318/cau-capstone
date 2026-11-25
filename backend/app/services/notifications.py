"""알림과 미제출 대응 흐름 (중간 발표 8번 슬라이드).

1분마다 도는 마감 판정 뒤에 run_alert_cycle이 이어서 돕니다.
- 중간 점검: 시작~마감의 절반이 지났는데 내용(본문·링크·파일)이 비어 있으면 담당자에게 CHECKIN
- 미제출: 미제출로 판정된 작업의 담당자에게 MISSED (조장에게 바로 가지 않고 본인에게 먼저)
- 24시간 응답 없음: 조장에게 LEADER_ALERT + 작업에 NO_RESPONSE 표시 (조장 화면의 띠)
같은 작업·사람·종류의 알림은 한 번만 만들어서(uq_notifications_once) 여러 번 돌아도 중복이 없습니다.

응답(진행 중 / 도움 요청 / 연장 요청)·재배정·조장 확인 목록도 여기서 처리합니다.
메일은 덤입니다: 보내다 실패해도 알림은 남습니다.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import event, exists, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import KST, kst_date, now_utc
from app.db.session import SessionLocal
from app.models import (
    AttentionDismissal,
    Task,
    TaskAssignee,
    TaskFlag,
    Team,
    TeamMember,
    User,
)
from app.models.codes import DONE_STATUSES, LEADER, MISSED
from app.models.notification import (
    ONCE_TYPES,
    ONCE_TYPES_SQL,
    RESPONDABLE_TYPES,
    Notification,
)
from app.services import task_state
from app.services.email import send_email
from app.services.projects import ProjectContext

logger = logging.getLogger("app.notifications")

NO_RESPONSE_HOURS = 24
MISSED_LOOKBACK = timedelta(days=2)  # 배포 직후 예전 미제출 작업에 알림이 한꺼번에 가지 않게


# ---------- 만들기 ----------

def _task_link(task: Task) -> str:
    base = get_settings().FRONTEND_URL.rstrip("/")
    return f"{base}/projects/{task.team_id}/tasks/{task.id}"


# 메일은 중요한 것만 (나머지는 앱 알림·띠만). 메일 양·스팸 분류·Gmail 하루 500통 제한 때문 (PR #22 리뷰)
MAIL_TYPES = frozenset({"MISSED", "LEADER_ALERT", "REASSIGNED"})
_OUTBOX = "mail_outbox"


def _queue_mail(db: Session, user_id: int, subject: str, body: str) -> None:
    """바로 보내지 않고 세션에 모아 둠 → commit이 성공한 뒤에만 보냄.
    (먼저 보내고 rollback되면 다음 주기에 알림을 또 만들고 같은 메일을 또 보내게 됨, PR #22 리뷰)"""
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        return
    db.info.setdefault(_OUTBOX, []).append((user.email, f"[팀온] {subject}", body))


@event.listens_for(Session, "after_commit")
def _send_queued_mail(session: Session) -> None:
    for to, subject, body in session.info.pop(_OUTBOX, []):
        try:
            send_email(to, subject, body)
        except Exception:  # 메일이 안 가도 앱 알림은 남음 (이미 저장됨)
            logger.exception("알림 메일 실패: %s", subject)


@event.listens_for(Session, "after_rollback")
def _drop_queued_mail(session: Session) -> None:
    session.info.pop(_OUTBOX, None)


def notify(
    db: Session,
    *,
    user_id: int,
    task: Task,
    type: str,
    message: str,
    actor_id: int | None = None,
    mail_subject: str | None = None,
) -> Notification | None:
    """알림 하나. ONCE_TYPES는 이미 있으면 None (중복 없음).
    MAIL_TYPES이고 메일 제목이 있으면 메일도 예약 (commit 성공 뒤에 나감)."""
    values = {
        "user_id": user_id, "team_id": task.team_id, "task_id": task.id,
        "type": type, "message": message, "actor_id": actor_id,
    }
    if type in ONCE_TYPES:
        stmt = (
            insert(Notification)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=["task_id", "user_id", "type"],
                # 부분 인덱스 조건을 SQL 글자 그대로 (바인드 값이면 psycopg가 5번째부터 prepared statement로 바꿀 때
                # Postgres가 인덱스를 못 찾아 "no unique constraint matching ON CONFLICT"로 실패함, 11/11 로컬 확인)
                index_where=text(ONCE_TYPES_SQL),
            )
            .returning(Notification.id)
        )
        new_id = db.execute(stmt).scalar()
        if new_id is None:
            return None
        n = db.get(Notification, new_id)
    else:
        n = Notification(**values)
        db.add(n)
        db.flush()
    if mail_subject and type in MAIL_TYPES:
        _queue_mail(db, user_id, mail_subject, f"{message}\n\n바로 가기: {_task_link(task)}")
    return n


def _leader_ids(db: Session, team_id: int) -> list[int]:
    return list(
        db.scalars(
            select(TeamMember.user_id).where(
                TeamMember.team_id == team_id, TeamMember.role == LEADER, TeamMember.left_at.is_(None)
            )
        )
    )


def _active_assignees(db: Session, task_id: int) -> list[int]:
    return list(
        db.scalars(
            select(TaskAssignee.user_id).where(TaskAssignee.task_id == task_id, TaskAssignee.status == "ACTIVE")
        )
    )


def _name(db: Session, user_id: int) -> str:
    u = db.get(User, user_id)
    return u.name if u else "팀원"


def _set_flag(db: Session, task: Task, user_id: int, type: str, *, by: int | None) -> None:
    on = db.scalar(
        select(TaskFlag.id).where(
            TaskFlag.task_id == task.id, TaskFlag.user_id == user_id, TaskFlag.type == type, TaskFlag.cleared_at.is_(None)
        )
    )
    if on is None:
        db.add(TaskFlag(task_id=task.id, user_id=user_id, type=type, created_by=by))


def _clear_flags(db: Session, task_id: int, user_id: int, types: tuple[str, ...], *, reason: str, by: int | None) -> None:
    now = now_utc()
    for f in db.scalars(
        select(TaskFlag).where(
            TaskFlag.task_id == task_id,
            TaskFlag.user_id == user_id,
            TaskFlag.type.in_(types),
            TaskFlag.cleared_at.is_(None),
        )
    ):
        f.cleared_at = now
        f.cleared_by = by
        f.clear_reason = reason


# ---------- 1분마다 ----------

@dataclass
class AlertResult:
    checkins: int = 0
    missed: int = 0
    escalated: int = 0


def checkin_point(task: Task) -> datetime:
    """중간 점검 시각: 시작일 0시(KST) ~ 마감의 가운데."""
    start = datetime.combine(task.start_date, time(0, 0), tzinfo=KST)
    return start + (task.due_at - start) / 2


def _live_tasks():
    team_alive = exists().where(Team.id == Task.team_id, Team.deleted_at.is_(None))
    return select(Task).where(Task.deleted_at.is_(None), team_alive)


def _send_checkins(db: Session, now: datetime) -> int:
    sent = 0
    for task in db.scalars(
        _live_tasks().where(Task.judged_at.is_(None), Task.due_at > now, Task.status.not_in(DONE_STATUSES))
    ).all():
        point = checkin_point(task)
        # 점검 시각이 지난 뒤에 만든 작업은 건너뜀: 만들자마자 "절반이 지났어요"가 가지 않게.
        # 배포 직후 예전 작업에 몰리는 것도 같이 막음 (PR #22 리뷰)
        if now < point or task.created_at >= point or task_state.has_content(db, task):
            continue
        for uid in _active_assignees(db, task.id):
            due = kst_date(task.due_at)
            msg = f"'{task.title}' 마감({due.month}/{due.day})까지 절반이 지났어요. 어떻게 돼 가요? 진행 중·도움 요청·연장 요청 중에 골라 주세요."
            if notify(db, user_id=uid, task=task, type="CHECKIN", message=msg, mail_subject=f"'{task.title}' 중간 점검"):
                sent += 1
    return sent


def _send_missed(db: Session, now: datetime) -> int:
    sent = 0
    for task in db.scalars(
        _live_tasks().where(Task.status == MISSED, Task.judged_at >= now - MISSED_LOOKBACK)
    ).all():
        for uid in _active_assignees(db, task.id):
            msg = (
                f"'{task.title}' 마감이 지났는데 제출된 내용이 없어요. 늦게라도 제출할 수 있어요. "
                f"상황을 알려 주세요 (진행 중·도움 요청·연장 요청). {NO_RESPONSE_HOURS}시간 동안 답이 없으면 조장에게 알려요."
            )
            if notify(db, user_id=uid, task=task, type="MISSED", message=msg, mail_subject=f"'{task.title}' 미제출 안내"):
                sent += 1
    return sent


def _escalate(db: Session, now: datetime) -> int:
    """미제출 알림에 24시간 답이 없고 작업이 아직 미제출이면 → 조장 알림 + NO_RESPONSE 표시."""
    sent = 0
    rows = db.execute(
        select(Notification, Task)
        .join(Task, Task.id == Notification.task_id)
        .where(
            Notification.type == "MISSED",
            Notification.responded_at.is_(None),
            Notification.created_at <= now - timedelta(hours=NO_RESPONSE_HOURS),
            Task.status == MISSED,
            Task.deleted_at.is_(None),
        )
    ).all()
    for n, task in rows:
        if n.user_id not in _active_assignees(db, task.id):
            continue  # 이미 재배정됨
        _set_flag(db, task, n.user_id, "NO_RESPONSE", by=None)
        who = _name(db, n.user_id)
        for leader in _leader_ids(db, task.team_id):
            if leader == n.user_id:
                continue
            msg = f"{who}님이 '{task.title}' 미제출 알림에 {NO_RESPONSE_HOURS}시간 동안 답이 없어요. 연락해 보거나 다른 팀원에게 재배정할 수 있어요."
            if notify(db, user_id=leader, task=task, type="LEADER_ALERT", message=msg, actor_id=n.user_id,
                      mail_subject=f"'{task.title}' 응답 없음"):
                sent += 1
    return sent


def run_alert_cycle(now: datetime | None = None, session_factory: Callable[[], Session] = SessionLocal) -> AlertResult:
    now = now or now_utc()
    result = AlertResult()
    for step, attr in ((_send_checkins, "checkins"), (_send_missed, "missed"), (_escalate, "escalated")):
        with session_factory() as db:
            try:
                setattr(result, attr, step(db, now))
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("알림 단계 실패: %s (다음 주기에 다시)", attr)
    return result


# ---------- 내 알림 ----------

def list_mine(db: Session, user: User, *, limit: int, unread_only: bool) -> list[Notification]:
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    return list(db.scalars(q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)))


def unread_count(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ) or 0


def _mine(db: Session, user: User, notification_id: int, *, lock: bool = False) -> Notification:
    q = select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
    n = db.scalar(q.with_for_update() if lock else q)
    if n is None:
        raise AppError(404, "NOTIFICATION_NOT_FOUND", "알림을 찾을 수 없어요.")
    return n


def mark_read(db: Session, user: User, notification_id: int) -> None:
    n = _mine(db, user, notification_id)
    if n.read_at is None:
        n.read_at = now_utc()
        db.commit()


def mark_all_read(db: Session, user: User) -> int:
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))).all()
    now = now_utc()
    for n in rows:
        n.read_at = now
    db.commit()
    return len(rows)


def can_respond(db: Session, n: Notification, task: Task | None) -> bool:
    return (
        n.type in RESPONDABLE_TYPES
        and n.responded_at is None
        and task is not None
        and task.deleted_at is None
        and task.status not in DONE_STATUSES
        and n.user_id in _active_assignees(db, task.id)
    )


def response_options(db: Session, n: Notification, task: Task | None) -> list[str]:
    """화면에 보여 줄 버튼. 조장이 담당인 작업이면 도움·연장을 '요청'할 사람이 자기뿐이라
    [진행 중]·[마감 바꾸기](EXTEND = 바로 바뀜)만 (11/21 동민 dev 테스트)."""
    if not can_respond(db, n, task):
        return []
    if n.user_id in _leader_ids(db, n.team_id):
        return ["IN_PROGRESS", "EXTEND"]
    return ["IN_PROGRESS", "HELP", "EXTEND"]


def respond(
    db: Session, user: User, notification_id: int, *, response: str, note: str | None, requested_due_date: date | None
) -> Notification:
    """담당자 응답. 진행 중 / 도움 요청(조장에게 알림 + 표시) / 연장 요청(원하는 날짜를 조장에게).
    조장 본인이 담당이면: 도움 요청은 없고, 연장은 요청 대신 그 날짜로 바로 바꿈."""
    n = _mine(db, user, notification_id, lock=True)
    if n.type not in RESPONDABLE_TYPES:
        raise AppError(400, "NOT_RESPONDABLE", "답할 수 있는 알림이 아니에요.")
    if n.responded_at is not None:
        raise AppError(409, "ALREADY_RESPONDED", "이미 답한 알림이에요.")
    task = db.get(Task, n.task_id) if n.task_id else None
    if not can_respond(db, n, task):
        raise AppError(409, "NO_LONGER_NEEDED", "이미 끝났거나 담당이 바뀐 작업이라 답하지 않아도 돼요.")
    now = now_utc()
    is_leader = user.id in _leader_ids(db, task.team_id)
    if is_leader and response == "HELP":
        raise AppError(400, "LEADER_SELF_HELP", "조장이 맡은 작업이라 도움 요청 대신 팀원에게 재배정하거나 마감을 바꿔 주세요.")
    if response == "EXTEND":
        if requested_due_date is None:
            raise AppError(400, "DUE_DATE_REQUIRED", "원하는 마감일을 골라 주세요.")
        if requested_due_date <= kst_date(task.due_at):
            raise AppError(400, "DUE_DATE_NOT_LATER", "지금 마감보다 뒤의 날짜를 골라 주세요.")
        if requested_due_date < kst_date(now):
            raise AppError(400, "DUE_DATE_PAST", "오늘 이후 날짜를 골라 주세요.")

    n.response = response
    n.response_note = note
    n.requested_due_date = requested_due_date if response == "EXTEND" else None
    n.responded_at = now
    n.read_at = n.read_at or now
    _clear_flags(db, task.id, user.id, ("NO_RESPONSE",), reason="RESPONDED", by=user.id)

    who = user.name
    extra = f" 메모: {note}" if note else ""
    if response == "HELP":
        _set_flag(db, task, user.id, "HELP_REQUESTED", by=user.id)
        for leader in _leader_ids(db, task.team_id):
            if leader != user.id:
                notify(db, user_id=leader, task=task, type="HELP_REQUESTED", actor_id=user.id,
                       message=f"{who}님이 '{task.title}'에 도움을 요청했어요.{extra}",
                       mail_subject=f"'{task.title}' 도움 요청")
    elif response == "EXTEND" and is_leader:  # 조장은 요청할 사람이 없음 → 바로 바꿈
        _change_due(db, task, user, requested_due_date)
    elif response == "EXTEND":
        d = requested_due_date
        for leader in _leader_ids(db, task.team_id):
            if leader != user.id:
                notify(db, user_id=leader, task=task, type="EXTENSION_REQUESTED", actor_id=user.id,
                       message=f"{who}님이 '{task.title}' 마감을 {d.month}/{d.day}로 미뤄 달라고 해요.{extra} 조장 확인 목록에서 [승인]하면 바로 바뀌어요.",
                       mail_subject=f"'{task.title}' 연장 요청")
    db.commit()
    db.refresh(n)
    return n


def _change_due(db: Session, task: Task, user: User, due: date) -> None:
    """마감 바꾸기 (조장). 작업 수정과 같은 길로 (기록·다시 열기·권한)."""
    from app.schemas.task import TaskUpdate
    from app.services import projects, tasks

    ctx = projects.get_project_context(db, project_id=task.team_id, user=user)
    tasks.update_task(db, ctx, task.id, TaskUpdate(due_date=due), commit=False)


def approve_extension(db: Session, ctx: ProjectContext, user: User, key: str) -> Task:
    """조장 확인 목록의 연장 요청 [승인]: 요청한 날짜로 바로 바꾸고 요청한 사람에게 알림 (11/21 동민).
    다른 날짜로 하고 싶으면 지금처럼 작업 수정에서 직접."""
    if not ctx.is_leader:
        raise AppError(403, "LEADER_ONLY", "조장만 승인할 수 있어요.")
    if not key.startswith("EXT:") or not key[4:].isdigit():
        raise AppError(404, "ATTENTION_NOT_FOUND", "그 연장 요청을 찾을 수 없어요.")
    n = db.get(Notification, int(key[4:]))
    task = db.get(Task, n.task_id) if n and n.task_id else None
    if n is None or n.response != "EXTEND" or task is None or task.team_id != ctx.team.id or task.deleted_at is not None:
        raise AppError(404, "ATTENTION_NOT_FOUND", "그 연장 요청을 찾을 수 없어요.")
    d = n.requested_due_date
    if kst_date(task.due_at) >= d or task.status in DONE_STATUSES:
        raise AppError(409, "EXTENSION_NOT_NEEDED", "이미 마감이 그 날짜 뒤이거나 끝난 작업이에요.")
    if d < kst_date(now_utc()):
        raise AppError(409, "EXTENSION_DATE_PAST", "요청한 날짜가 지났어요. 작업 수정에서 새 마감을 정해 주세요.")
    _change_due(db, task, user, d)
    notify(db, user_id=n.user_id, task=task, type="EXTENSION_APPROVED", actor_id=user.id,
           message=f"{user.name}님이 '{task.title}' 마감을 {d.month}/{d.day}로 바꿨어요.")
    if db.scalar(select(AttentionDismissal.id).where(AttentionDismissal.team_id == ctx.team.id,
                                                     AttentionDismissal.key == key)) is None:
        db.add(AttentionDismissal(team_id=ctx.team.id, key=key, dismissed_by=user.id))
    db.commit()
    db.refresh(task)
    return task


# ---------- 담당 지정 알림 (11/21 동민) ----------
# 규칙: ① 남이 정했을 때만 (내가 나를 정하면 안 보냄) ② 한 번 행동하면 한 번 (계획 넣기로 4개를 받아도 하나)
#       ③ 안 읽은 같은 알림이 MERGE_MINUTES 안에 있으면 합침. 메일은 안 보냄 (앱 알림만)
MERGE_MINUTES = 10
_EVENTS = "assign_events"


def queue_assignment(db: Session, *, actor_id: int, task: Task, added: list[int], removed: list[int]) -> None:
    """작업을 만들거나 담당을 바꿀 때 부름. 실제 알림은 commit 직전에 모아서 (_flush_assignments)."""
    if task.ai_assignment is not None:
        return
    db.info.setdefault(_EVENTS, []).append((actor_id, task.id, task.title, task.team_id,
                                            [u for u in added if u != actor_id], [u for u in removed if u != actor_id]))


def _title(t: str) -> str:
    return t if len(t) <= 30 else t[:29] + "…"


def _assign_message(type_: str, actor: str, titles: list[str]) -> str:
    n = len(titles)
    if type_ == "ASSIGNED":
        return (f"{actor}님이 '{_title(titles[0])}' 작업을 맡겼어요." if n == 1
                else f"{actor}님이 작업 {n}개를 맡겼어요: '{_title(titles[0])}' 외 {n - 1}개")
    return (f"{actor}님이 '{_title(titles[0])}' 담당을 바꿨어요. 이제 맡지 않아도 돼요." if n == 1
            else f"{actor}님이 작업 {n}개의 담당을 바꿨어요. 이제 맡지 않아도 돼요: '{_title(titles[0])}' 외 {n - 1}개")


def _flush_assignments(session: Session) -> None:
    events = session.info.pop(_EVENTS, None)
    if not events:
        return
    groups: dict[tuple[int, str, int, int], dict[int, str]] = {}  # (받는 사람, 종류, 한 사람, 팀) → {작업: 제목}
    for actor, task_id, title, team_id, added, removed in events:
        for uid in added:
            groups.setdefault((uid, "ASSIGNED", actor, team_id), {})[task_id] = title
            groups.get((uid, "ASSIGNEE_REMOVED", actor, team_id), {}).pop(task_id, None)
        for uid in removed:
            groups.setdefault((uid, "ASSIGNEE_REMOVED", actor, team_id), {})[task_id] = title
            groups.get((uid, "ASSIGNED", actor, team_id), {}).pop(task_id, None)
    since = now_utc() - timedelta(minutes=MERGE_MINUTES)
    for (uid, type_, actor, team_id), tasks_ in groups.items():
        if not tasks_:
            continue
        actor_name = _name(session, actor)
        old = session.scalar(select(Notification).where(
            Notification.user_id == uid, Notification.type == type_, Notification.actor_id == actor,
            Notification.team_id == team_id, Notification.read_at.is_(None), Notification.created_at >= since)
            .order_by(Notification.id.desc()).limit(1))
        if old is not None:  # 안 읽은 알림에 합침
            ids = list((old.data or {}).get("task_ids") or [old.task_id])
            titles = list((old.data or {}).get("titles") or [])
            for tid, t in tasks_.items():
                if tid not in ids:
                    ids.append(tid)
                    titles.append(t)
            old.data = {"task_ids": ids, "titles": titles}
            old.message = _assign_message(type_, actor_name, titles or list(tasks_.values()))
            continue
        ids, titles = list(tasks_), list(tasks_.values())
        session.add(Notification(user_id=uid, team_id=team_id, task_id=ids[0], type=type_, actor_id=actor,
                                 message=_assign_message(type_, actor_name, titles),
                                 data={"task_ids": ids, "titles": titles}))
    session.flush()


@event.listens_for(Session, "before_commit")
def _before_commit(session: Session) -> None:
    _flush_assignments(session)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(_EVENTS, None)


# ---------- 재배정 (조장) ----------

def reassign(db: Session, ctx: ProjectContext, task: Task, *, from_user_id: int, to_user_id: int) -> int:
    """from의 담당을 끝내고 to에게 넘김. 기록: from에게 REASSIGNED(영구), to가 나중에 제출하면 COVERED(대신 완료)."""
    if not ctx.is_leader:
        raise AppError(403, "LEADER_ONLY", "재배정은 조장만 할 수 있어요.")
    if from_user_id == to_user_id:
        raise AppError(400, "SAME_PERSON", "다른 팀원을 골라 주세요.")
    if task.status in DONE_STATUSES:
        raise AppError(409, "ALREADY_SUBMITTED", "이미 제출된 작업은 재배정할 수 없어요.")
    current = _active_assignees(db, task.id)
    if from_user_id not in current:
        raise AppError(400, "NOT_ASSIGNEE", "지금 이 작업의 담당자가 아니에요.")
    if to_user_id in current:
        raise AppError(400, "ALREADY_ASSIGNEE", "이미 이 작업의 담당자예요.")
    member = db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == task.team_id, TeamMember.user_id == to_user_id, TeamMember.left_at.is_(None)
        )
    )
    if member is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "이 프로젝트의 팀원이 아니에요.")

    from app.models import TaskEditLog

    now = now_utc()
    me = ctx.member.user_id
    row = db.scalar(
        select(TaskAssignee).where(
            TaskAssignee.task_id == task.id, TaskAssignee.user_id == from_user_id, TaskAssignee.status == "ACTIVE"
        )
    )
    row.status = "ENDED"
    row.ended_at = now
    row.end_reason = "REASSIGNED"
    db.add(TaskAssignee(task_id=task.id, team_id=task.team_id, user_id=to_user_id, assigned_by=me, start_reason="REASSIGNED"))
    new = sorted([u for u in current if u != from_user_id] + [to_user_id])
    db.add(TaskEditLog(task_id=task.id, field="ASSIGNEES", old_value=sorted(current), new_value=new, edited_by=me))
    db.add(TaskFlag(task_id=task.id, user_id=from_user_id, type="REASSIGNED", created_by=me))
    _clear_flags(db, task.id, from_user_id, ("NO_RESPONSE", "HELP_REQUESTED"), reason="REASSIGNED", by=me)

    from_name, to_name = _name(db, from_user_id), _name(db, to_user_id)
    late = " 마감이 지났지만 지금 제출할 수 있어요." if task.status == MISSED else ""
    notify(db, user_id=to_user_id, task=task, type="REASSIGNED", actor_id=me,
           message=f"'{task.title}'을(를) {from_name}님 대신 맡게 됐어요.{late}",
           mail_subject=f"'{task.title}' 담당이 됐어요")
    notify(db, user_id=from_user_id, task=task, type="REASSIGNED_AWAY", actor_id=me,
           message=f"'{task.title}'의 담당이 {to_name}님으로 바뀌었어요.")
    db.commit()
    return to_user_id


def mark_covered_on_submit(db: Session, task: Task, submitter_id: int) -> None:
    """재배정된 작업을 새 담당자가 제출하면 '대신 완료' 기록 (submit_task에서 부름)."""
    reassigned = db.scalar(
        select(TaskFlag.id).where(
            TaskFlag.task_id == task.id, TaskFlag.type == "REASSIGNED", TaskFlag.user_id != submitter_id
        )
    )
    if reassigned is not None:
        _set_flag(db, task, submitter_id, "COVERED", by=submitter_id)
    _clear_flags(db, task.id, submitter_id, ("NO_RESPONSE", "HELP_REQUESTED"), reason="SUBMITTED", by=submitter_id)


def notify_unassigned(db: Session, tasks: list[Task], *, who_id: int, why: str) -> None:
    """팀원이 스스로 나가거나 탈퇴해서 담당자가 아무도 없게 된 작업 → 조장에게 (내보내기는 조장이 이미 앎)."""
    db.flush()  # 방금 끝낸 담당(ENDED)이 아래 조회에 보이게 (세션 autoflush 꺼짐)
    who = _name(db, who_id)
    for task in tasks:
        if _active_assignees(db, task.id):
            continue  # 다른 담당자가 남아 있음
        for leader in _leader_ids(db, task.team_id):
            if leader != who_id:
                notify(db, user_id=leader, task=task, type="UNASSIGNED", actor_id=who_id,
                       message=f"{who}님이 {why} '{task.title}' 담당자가 없어요. 작업 수정에서 담당자를 다시 정해 주세요.",
                       mail_subject=f"'{task.title}' 담당자 없음")


# ---------- 조장 확인 목록 (띠) ----------

@dataclass
class Attention:
    kind: str  # NO_RESPONSE · HELP_REQUESTED · EXTENSION_REQUESTED · NO_ASSIGNEE
    task: Task
    user_id: int | None  # NO_ASSIGNEE면 마지막 담당자 (없으면 None)
    since: datetime
    flag_id: int | None = None
    requested_due_date: date | None = None
    note: str | None = None
    key: str = ""  # '확인했어요'에 쓰는 값 (FLAG:11 · EXT:45 · NA:7:1731300000)


def attention(db: Session, ctx: ProjectContext) -> list[Attention]:
    out: list[Attention] = []
    dismissed = set(db.scalars(select(AttentionDismissal.key).where(AttentionDismissal.team_id == ctx.team.id)))
    for f, task in db.execute(
        select(TaskFlag, Task)
        .join(Task, Task.id == TaskFlag.task_id)
        .where(
            Task.team_id == ctx.team.id,
            Task.deleted_at.is_(None),
            TaskFlag.type.in_(("NO_RESPONSE", "HELP_REQUESTED")),
            TaskFlag.cleared_at.is_(None),
        )
        .order_by(TaskFlag.created_at)
    ).all():
        note = None
        if f.type == "HELP_REQUESTED":
            note = db.scalar(
                select(Notification.response_note).where(
                    Notification.task_id == task.id, Notification.user_id == f.user_id, Notification.response == "HELP"
                ).order_by(Notification.responded_at.desc()).limit(1)
            )
        out.append(Attention(f.type, task, f.user_id, f.created_at, flag_id=f.id, note=note, key=f"FLAG:{f.id}"))
    # 담당자 없음: 나가기·탈퇴·내보내기로 담당자가 빈 작업 (마감 판정도 멈춰 있음)
    has_assignee = exists().where(TaskAssignee.task_id == Task.id, TaskAssignee.status == "ACTIVE")
    for task in db.scalars(
        select(Task)
        .where(Task.team_id == ctx.team.id, Task.deleted_at.is_(None), Task.status.not_in(DONE_STATUSES), ~has_assignee,
               Task.ai_assignment.is_(None))  # AI 팀원 작업은 원래 사람 담당자가 없음
        .order_by(Task.due_at)
    ).all():
        last = db.scalar(
            select(TaskAssignee).where(TaskAssignee.task_id == task.id).order_by(TaskAssignee.ended_at.desc().nulls_last()).limit(1)
        )
        since = last.ended_at if last and last.ended_at else task.created_at
        key = f"NA:{task.id}:{int(since.timestamp())}"
        if key not in dismissed:
            out.append(Attention("NO_ASSIGNEE", task, last.user_id if last else None, since, key=key))
    # 연장 요청: 아직 마감이 그 날짜 전이고 작업이 안 끝났으면
    for n, task in db.execute(
        select(Notification, Task)
        .join(Task, Task.id == Notification.task_id)
        .where(
            Task.team_id == ctx.team.id,
            Task.deleted_at.is_(None),
            Task.status.not_in(DONE_STATUSES),
            Notification.response == "EXTEND",
        )
        .order_by(Notification.responded_at)
    ).all():
        if (
            n.requested_due_date
            and kst_date(task.due_at) < n.requested_due_date
            and n.user_id in _active_assignees(db, task.id)
            and f"EXT:{n.id}" not in dismissed
        ):
            out.append(Attention("EXTENSION_REQUESTED", task, n.user_id, n.responded_at,
                                 requested_due_date=n.requested_due_date, note=n.response_note, key=f"EXT:{n.id}"))
    return out


def dismiss_key(db: Session, ctx: ProjectContext, key: str) -> None:
    """띠의 어느 항목이든 '확인했어요'. 응답 없음·도움 요청은 표시를 끄고, 연장 요청·담당자 없음은 내렸다고 기록."""
    if not ctx.is_leader:
        raise AppError(403, "LEADER_ONLY", "조장만 할 수 있어요.")
    if key.startswith("FLAG:") and key[5:].isdigit():
        return dismiss(db, ctx, int(key[5:]))
    if key not in {a.key for a in attention(db, ctx)}:
        raise AppError(404, "ATTENTION_NOT_FOUND", "이미 정리됐거나 없는 항목이에요.")
    db.add(AttentionDismissal(team_id=ctx.team.id, key=key, dismissed_by=ctx.member.user_id))
    db.commit()


def dismiss(db: Session, ctx: ProjectContext, flag_id: int) -> None:
    """조장이 확인했어요(연락함 등) → 띠에서 내림."""
    if not ctx.is_leader:
        raise AppError(403, "LEADER_ONLY", "조장만 할 수 있어요.")
    f = db.scalar(
        select(TaskFlag)
        .join(Task, Task.id == TaskFlag.task_id)
        .where(TaskFlag.id == flag_id, Task.team_id == ctx.team.id, TaskFlag.type.in_(("NO_RESPONSE", "HELP_REQUESTED")))
    )
    if f is None or f.cleared_at is not None:
        raise AppError(404, "FLAG_NOT_FOUND", "이미 정리됐거나 없는 항목이에요.")
    f.cleared_at = now_utc()
    f.cleared_by = ctx.member.user_id
    f.clear_reason = "DISMISSED"
    db.commit()
