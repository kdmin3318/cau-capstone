"""1분마다 도는 마감 자동 판정 (10/12 판정 규칙)."""

from datetime import datetime, timedelta

from sqlalchemy import select, text

from app.core.time import now_utc, today_kst
from app.db.session import SessionLocal
from app.models import Submission, TaskStatusLog
from app.services import judgment
from app.services.judgment import run_judgment_cycle
from tests.test_tasks import _base, _create, _move_due_to_past


def _detail(client, project, who, task_id):
    return client.get(f"{_base(project)}/{task_id}", headers=who.headers).json()


def _make_task(client, project, people, content=None, link=None):
    s = people["seoyeon"]
    t = _create(client, project, people["minjun"], assignee_ids=[s.id], due_date=today_kst().isoformat()).json()
    if content is not None:
        client.put(f"{_base(project)}/{t['id']}/page", json={"content": content}, headers=s.headers)
    if link is not None:
        client.post(f"{_base(project)}/{t['id']}/links", json={"url": link}, headers=s.headers)
    return t


def _after_due(task):
    """오늘 23:59:59 마감 작업을 그 1분 뒤 시각으로 판정."""
    return datetime.fromisoformat(task["due_at"]) + timedelta(minutes=1)


def test_nothing_happens_before_due(client, project, people):
    t = _make_task(client, project, people)
    assert run_judgment_cycle(now=now_utc()).judged == 0
    assert _detail(client, project, people["minjun"], t["id"])["status"] == "NOT_STARTED"
    assert _detail(client, project, people["minjun"], t["id"])["judged_at"] is None


def test_no_content_becomes_missed(client, project, people, db):
    t = _make_task(client, project, people, content="   \n  ")
    res = run_judgment_cycle(now=_after_due(t))
    assert res.judged == 1 and res.failed == 0
    d = _detail(client, project, people["minjun"], t["id"])
    assert d["status"] == "MISSED"
    assert d["judged_at"] is not None
    log = db.scalars(select(TaskStatusLog).where(TaskStatusLog.task_id == t["id"]).order_by(TaskStatusLog.id.desc())).first()
    assert (log.from_status, log.to_status, log.reason, log.changed_by) == ("NOT_STARTED", "MISSED", "DEADLINE_PASSED", None)


def test_content_without_submit_is_auto_submitted(client, project, people, db):
    t = _make_task(client, project, people, content="브랜드 A")
    run_judgment_cycle(now=_after_due(t))
    d = _detail(client, project, people["minjun"], t["id"])
    assert d["status"] == "SUBMITTED"
    assert d["flags"] == []
    sub = db.scalar(select(Submission))
    assert sub.kind == "AUTO" and sub.content_snapshot == "브랜드 A" and sub.submitted_by is None


def test_link_only_counts_as_content(client, project, people):
    t = _make_task(client, project, people, link="https://a.com")
    run_judgment_cycle(now=_after_due(t))
    assert _detail(client, project, people["minjun"], t["id"])["status"] == "SUBMITTED"


def test_already_submitted_stays(client, project, people, db):
    t = _make_task(client, project, people, content="끝")
    client.post(f"{_base(project)}/{t['id']}/submit", headers=people["seoyeon"].headers)
    run_judgment_cycle(now=_after_due(t))
    d = _detail(client, project, people["minjun"], t["id"])
    assert d["status"] == "SUBMITTED" and d["judged_at"] is not None
    assert db.scalar(text("SELECT count(*) FROM submissions")) == 1  # 자동 제출본이 더 생기지 않음


def test_judged_only_once(client, project, people, db):
    t = _make_task(client, project, people, content="a")
    assert run_judgment_cycle(now=_after_due(t)).judged == 1
    assert run_judgment_cycle(now=_after_due(t) + timedelta(minutes=1)).judged == 0
    assert db.scalar(text("SELECT count(*) FROM submissions")) == 1


def test_deleted_or_unassigned_tasks_are_skipped(client, project, people, db):
    t1 = _make_task(client, project, people)
    t2 = _make_task(client, project, people)
    client.delete(f"{_base(project)}/{t1['id']}", headers=people["minjun"].headers)
    db.execute(text("UPDATE task_assignees SET status='ENDED', ended_at=now(), end_reason='REMOVED' WHERE task_id=:id"), {"id": t2["id"]})
    db.commit()
    assert run_judgment_cycle(now=_after_due(t2)).judged == 0


def test_missed_then_late_submit(client, project, people):
    t = _make_task(client, project, people)
    run_judgment_cycle(now=_after_due(t))
    # 실제 시각은 아직 마감 전이라, 마감 뒤 상황을 만들려고 DB에서 마감을 어제로 옮김
    with SessionLocal() as s:
        _move_due_to_past(s, t["id"])
    base = f"{_base(project)}/{t['id']}"
    h = people["seoyeon"].headers
    # 마감 뒤 저장해도 상태 그대로, 완료하기는 제출됨 + 지각
    assert client.put(f"{base}/page", json={"content": "늦음"}, headers=h).json()["status"] == "MISSED"
    d = client.post(f"{base}/submit", headers=h).json()
    assert d["status"] == "SUBMITTED" and d["flags"] == ["LATE"]


def test_failure_on_one_task_does_not_stop_others(client, project, people, monkeypatch):
    t1 = _make_task(client, project, people)
    t2 = _make_task(client, project, people)
    real = judgment.judge_task

    def flaky(db, task, now):
        if task.id == t1["id"]:
            raise RuntimeError("boom")
        return real(db, task, now)

    monkeypatch.setattr(judgment, "judge_task", flaky)
    res = run_judgment_cycle(now=_after_due(t2))
    assert (res.judged, res.failed) == (1, 1)
    assert _detail(client, project, people["minjun"], t1["id"])["judged_at"] is None  # 다음 주기에 다시
    monkeypatch.setattr(judgment, "judge_task", real)
    assert run_judgment_cycle(now=_after_due(t2)).judged == 1
