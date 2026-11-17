"""잠수 방지 효과 지표 (11/17). 서비스 목적 "팀플 잠수 방지"가 실제로 되는지를 DB 기록으로 잼.

    python -m app.scripts.participation_metrics            # 최근 60일에 마감이 지난 작업
    python -m app.scripts.participation_metrics --days 30 --team 3

무엇을 재나 (사람이 맡은 작업만, AI 팀원 작업·지운 작업 제외)
- 제때 낸 비율: 마감 전에 제출(완료하기)했거나 마감 시각에 내용이 있어 자동 제출된 작업
- 미제출 비율: 마감까지 아무것도 없어서 '미제출'이 된 작업
- 늦게라도 낸 비율: 미제출이 된 작업 중 나중에 제출된 것 (미제출 알림이 효과가 있는지)
- 중간 점검 반응: 중간 점검 알림에 답한 비율, 알림 뒤 24시간 안에 쓰기 시작한 비율, 시작까지 걸린 시간(중앙값)
- 미제출 알림 응답률, 조장 알림까지 간 비율 (24시간 응답 없음), 재배정된 작업 비율
- 아무것도 안 낸 사람: 마감 지난 작업을 맡았는데 하나도 안 낸 팀원 비율 (잠수 의심)

해석할 때: 비교 기준이 있어야 효과라고 말할 수 있어요. (1) 알림을 받은 작업 vs 안 받은 작업,
(2) 같은 팀의 도입 전(카톡만 쓰던 학기) 설문 값, (3) 기능을 켜기 전후 — 셋 중 하나와 같이 보여 주세요.
"""

import argparse
import statistics
from datetime import timedelta

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.time import now_utc
from app.db.session import SessionLocal
from app.models import Notification, Submission, Task, TaskAssignee, TaskStatusLog

STARTED = ("DRAFTING", "NEEDS_REVISION", "COMPLETED", "SUBMITTED", "SUBMITTED_PARTIAL")


def _ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def collect(db: Session, *, days: int = 60, team_id: int | None = None, now=None) -> dict:
    now = now or now_utc()
    since = now - timedelta(days=days)
    has_person = exists().where(TaskAssignee.task_id == Task.id)
    q = select(Task).where(Task.deleted_at.is_(None), Task.ai_assignment.is_(None), has_person,
                           Task.due_at <= now, Task.due_at >= since)
    if team_id is not None:
        q = q.where(Task.team_id == team_id)
    tasks = list(db.scalars(q))
    ids = [t.id for t in tasks]
    due = {t.id: t.due_at for t in tasks}
    if not ids:
        return {"마감 지난 작업": 0}

    subs: dict[int, list[Submission]] = {}
    for s in db.scalars(select(Submission).where(Submission.task_id.in_(ids)).order_by(Submission.submitted_at)):
        subs.setdefault(s.task_id, []).append(s)
    missed = set(db.scalars(select(TaskStatusLog.task_id).where(TaskStatusLog.task_id.in_(ids),
                                                                TaskStatusLog.to_status == "MISSED")))
    # 한 번이라도 미제출이 된 작업은 제때가 아님 (그 뒤 제출은 늦은 제출)
    on_time = {i for i in ids if i not in missed and any(not s.is_late and s.submitted_at <= due[i] + timedelta(minutes=5)
                                                         for s in subs.get(i, []))}
    late_after_missed = {i for i in missed if subs.get(i)}

    notes = list(db.scalars(select(Notification).where(Notification.task_id.in_(ids))))
    checkins = [n for n in notes if n.type == "CHECKIN"]
    missed_notes = [n for n in notes if n.type == "MISSED"]
    leader_alerts = {n.task_id for n in notes if n.type == "LEADER_ALERT"}
    reassigned = set(db.scalars(select(TaskAssignee.task_id).where(TaskAssignee.task_id.in_(ids),
                                                                   TaskAssignee.start_reason == "REASSIGNED")))

    # 중간 점검 뒤 처음 '작성 중' 이상이 된 시각
    first_start: dict[int, object] = {}
    for tid, at in db.execute(select(TaskStatusLog.task_id, TaskStatusLog.created_at).where(
            TaskStatusLog.task_id.in_([n.task_id for n in checkins] or [-1]), TaskStatusLog.to_status.in_(STARTED))
            .order_by(TaskStatusLog.created_at)):
        first_start.setdefault(tid, []).append(at)
    hours = []
    within_day = 0
    for n in checkins:
        after = [at for at in first_start.get(n.task_id, []) if at >= n.created_at]
        if after:
            h = (after[0] - n.created_at).total_seconds() / 3600
            hours.append(h)
            within_day += h <= 24

    # 마감 지난 작업을 맡았는데 하나도 안 낸 사람 (잠수 의심)
    owners: dict[int, set[int]] = {}
    for tid, uid in db.execute(select(TaskAssignee.task_id, TaskAssignee.user_id).where(TaskAssignee.task_id.in_(ids))):
        owners.setdefault(uid, set()).add(tid)
    submitted_by = {(s.task_id, s.submitted_by) for v in subs.values() for s in v}
    auto = {i for i, v in subs.items() if any(s.submitted_by is None for s in v)}  # 마감 자동 제출 = 담당자가 쓴 내용
    silent = [u for u, ts in owners.items() if not any((t, u) in submitted_by or t in auto for t in ts)]

    n = len(ids)
    return {
        "마감 지난 작업": n,
        "제때 낸 비율": _ratio(len(on_time), n),
        "미제출 비율": _ratio(len(missed), n),
        "늦게라도 낸 비율 (미제출 중)": _ratio(len(late_after_missed), len(missed)),
        "중간 점검 알림 수": len(checkins),
        "중간 점검 응답률": _ratio(sum(c.responded_at is not None for c in checkins), len(checkins)),
        "중간 점검 뒤 24시간 안에 시작한 비율": _ratio(within_day, len(checkins)),
        "중간 점검 뒤 시작까지 시간 (중앙값, 시간)": statistics.median(hours) if hours else None,
        "미제출 알림 응답률": _ratio(sum(m.responded_at is not None for m in missed_notes), len(missed_notes)),
        "조장 알림까지 간 비율 (미제출 중)": _ratio(len(leader_alerts & missed), len(missed)),
        "재배정된 작업 비율": _ratio(len(reassigned), n),
        "아무것도 안 낸 담당자 비율 (잠수 의심)": _ratio(len(silent), len(owners)),
    }


def _fmt(key: str, v) -> str:
    if v is None:
        return "- (기록 없음)"
    if "비율" in key or "응답률" in key:
        return f"{v:.0%}"
    return f"{v:.1f}" if isinstance(v, float) else str(v)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=60)
    p.add_argument("--team", type=int)
    a = p.parse_args()
    with SessionLocal() as db:
        result = collect(db, days=a.days, team_id=a.team)
    print(f"잠수 방지 지표 · 최근 {a.days}일에 마감이 지난 작업" + (f" (팀 {a.team})" if a.team else ""))
    for k, v in result.items():
        print(f"  {k:<36}{_fmt(k, v)}")


if __name__ == "__main__":
    main()
