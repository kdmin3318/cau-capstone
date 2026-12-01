"""알림·미제출 대응: 중간 점검, 미제출 알림, 24시간 응답 없음 → 조장, 응답, 재배정, 대신 완료, 조장 확인 목록."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.core.time import today_kst
from app.models import Notification, TaskFlag
from app.services.judgment import run_judgment_cycle
from app.services.notifications import checkin_point, run_alert_cycle
from tests.test_tasks import _base, _create


def _task(client, project, people, *, days=3, assignees=None):
    s = people["seoyeon"]
    ids = assignees or [s.id]
    t = _create(
        client,
        project,
        people["minjun"],
        assignee_ids=ids,
        start_date=today_kst().isoformat(),
        due_date=(today_kst() + timedelta(days=days)).isoformat(),
    ).json()
    # 11/21부터 남이 담당으로 정하면 'ASSIGNED' 알림이 옴 → 이 파일은 점검·미제출 알림을 보니까 지움
    # (담당 지정 알림은 tests/test_assignment_notifications.py)
    from sqlalchemy import delete

    from app.db.session import SessionLocal

    with SessionLocal() as d:
        d.execute(delete(Notification).where(Notification.type == "ASSIGNED"))
        d.commit()
    return t


def _due(t):
    return datetime.fromisoformat(t["due_at"])


def _mine(client, who, **params):
    return client.get("/api/notifications", params=params, headers=who.headers).json()


def _missed_task(client, project, people, **kw):
    t = _task(client, project, people, days=0, **kw)
    run_judgment_cycle(now=_due(t) + timedelta(minutes=1))
    return t


# ---------- 중간 점검 ----------

def test_checkin_at_halfway_when_empty(client, project, people, db):
    t = _task(client, project, people)
    from app.models import Task

    mid = checkin_point(db.get(Task, t["id"]))
    assert run_alert_cycle(mid - timedelta(minutes=1)).checkins == 0
    assert run_alert_cycle(mid + timedelta(minutes=1)).checkins == 1
    assert run_alert_cycle(mid + timedelta(minutes=2)).checkins == 0  # 한 번만

    items = _mine(client, people["seoyeon"])
    assert len(items) == 1
    n = items[0]
    assert n["type"] == "CHECKIN" and n["can_respond"] is True and "절반" in n["message"]
    assert n["task"]["id"] == t["id"] and n["link_path"] == f"/projects/{project['id']}/tasks/{t['id']}"
    assert _mine(client, people["minjun"]) == []  # 조장에게는 안 감


def test_no_checkin_when_work_started(client, project, people, db):
    t = _task(client, project, people)
    client.put(f"{_base(project)}/{t['id']}/page", json={"content": "조사 시작"}, headers=people["seoyeon"].headers)
    from app.models import Task

    assert run_alert_cycle(checkin_point(db.get(Task, t["id"])) + timedelta(hours=1)).checkins == 0


# ---------- 미제출 → 본인 먼저 → 24시간 뒤 조장 ----------

def test_missed_goes_to_assignee_then_leader_after_24h(client, project, people, db):
    t = _missed_task(client, project, people)
    s, lead = people["seoyeon"], people["minjun"]
    items = _mine(client, s)
    assert [n["type"] for n in items] == ["MISSED"] and items[0]["can_respond"]
    assert _mine(client, lead) == []  # 바로 조장에게 가지 않음

    later = _due(t) + timedelta(hours=25)
    assert run_alert_cycle(later).escalated == 1
    assert run_alert_cycle(later + timedelta(minutes=1)).escalated == 0
    alert = _mine(client, lead)[0]
    assert alert["type"] == "LEADER_ALERT" and alert["actor"]["name"] == "서연" and "24시간" in alert["message"]
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert [(a["kind"], a["user"]["name"]) for a in att] == [("NO_RESPONSE", "서연")]
    # 팀원에게는 빈 목록
    assert client.get(f"/api/projects/{project['id']}/attention", headers=s.headers).json() == []

    # 늦게라도 답하면 띠에서 내려감
    client.post(f"/api/notifications/{items[0]['id']}/respond", json={"response": "IN_PROGRESS"}, headers=s.headers)
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []


def test_response_within_24h_stops_escalation(client, project, people):
    t = _missed_task(client, project, people)
    s = people["seoyeon"]
    n = _mine(client, s)[0]
    res = client.post(f"/api/notifications/{n['id']}/respond", json={"response": "IN_PROGRESS", "note": " 오늘 밤에 올릴게요 "}, headers=s.headers)
    assert res.status_code == 200 and res.json()["response"] == "IN_PROGRESS" and res.json()["can_respond"] is False
    assert run_alert_cycle(_due(t) + timedelta(hours=30)).escalated == 0
    again = client.post(f"/api/notifications/{n['id']}/respond", json={"response": "HELP"}, headers=s.headers)
    assert again.status_code == 409 and again.json()["code"] == "ALREADY_RESPONDED"


def test_old_missed_tasks_do_not_flood_on_deploy(client, project, people, db):
    t = _task(client, project, people, days=0)
    run_judgment_cycle(now=_due(t) + timedelta(minutes=1))
    db.execute(text("DELETE FROM notifications"))
    db.execute(text("UPDATE tasks SET judged_at = judged_at - interval '5 days'"))
    db.commit()
    assert run_alert_cycle(_due(t) + timedelta(minutes=2)).missed == 0


# ---------- 도움·연장 요청 ----------

def test_help_request_reaches_leader(client, project, people, db):
    t = _missed_task(client, project, people)
    s, lead = people["seoyeon"], people["minjun"]
    n = _mine(client, s)[0]
    client.post(f"/api/notifications/{n['id']}/respond", json={"response": "HELP", "note": "자료를 못 찾겠어요"}, headers=s.headers)
    got = _mine(client, lead)[0]
    assert got["type"] == "HELP_REQUESTED" and "자료를 못 찾겠어요" in got["message"]
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert att[0]["kind"] == "HELP_REQUESTED" and att[0]["note"] == "자료를 못 찾겠어요"
    detail = client.get(f"{_base(project)}/{t['id']}", headers=lead.headers).json()
    assert "HELP_REQUESTED" in [f["type"] if isinstance(f, dict) else f for f in detail["flags"]]

    # 조장이 '확인했어요'
    res = client.post(f"/api/projects/{project['id']}/attention/{att[0]['flag_id']}/dismiss", headers=lead.headers)
    assert res.status_code == 204
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []
    assert client.post(f"/api/projects/{project['id']}/attention/{att[0]['flag_id']}/dismiss", headers=s.headers).status_code == 403


def test_extension_request(client, project, people):
    t = _missed_task(client, project, people)
    s, lead = people["seoyeon"], people["minjun"]
    n = _mine(client, s)[0]
    url = f"/api/notifications/{n['id']}/respond"
    assert client.post(url, json={"response": "EXTEND"}, headers=s.headers).json()["code"] == "DUE_DATE_REQUIRED"
    past = (today_kst() - timedelta(days=1)).isoformat()
    assert client.post(url, json={"response": "EXTEND", "requested_due_date": past}, headers=s.headers).status_code == 400
    want = (today_kst() + timedelta(days=2)).isoformat()
    res = client.post(url, json={"response": "EXTEND", "requested_due_date": want}, headers=s.headers)
    assert res.status_code == 200 and res.json()["requested_due_date"] == want
    assert _mine(client, lead)[0]["type"] == "EXTENSION_REQUESTED"
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert att[0]["kind"] == "EXTENSION_REQUESTED" and att[0]["requested_due_date"] == want
    # 조장이 마감을 그 날짜로 바꾸면 목록에서 사라짐
    client.patch(f"{_base(project)}/{t['id']}", json={"due_date": want}, headers=lead.headers)
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []


# ---------- 재배정·대신 완료 ----------

def test_reassign_missed_task_and_cover(client, project, people, db):
    t = _missed_task(client, project, people)
    s, h, lead = people["seoyeon"], people["hyunwoo"], people["minjun"]
    run_alert_cycle(_due(t) + timedelta(hours=25))  # 응답 없음 → 띠

    url = f"{_base(project)}/{t['id']}/reassign"
    assert client.post(url, json={"from_user_id": s.id, "to_user_id": h.id}, headers=s.headers).status_code == 403
    assert client.post(url, json={"from_user_id": h.id, "to_user_id": s.id}, headers=lead.headers).json()["code"] == "NOT_ASSIGNEE"
    res = client.post(url, json={"from_user_id": s.id, "to_user_id": h.id}, headers=lead.headers)
    assert res.status_code == 200
    assert [a["user_id"] for a in res.json()["assignees"]] == [h.id]
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []

    assert _mine(client, h)[0]["type"] == "REASSIGNED" and "대신" in _mine(client, h)[0]["message"]
    old = _mine(client, s)
    assert old[0]["type"] == "REASSIGNED_AWAY"
    missed_n = next(n for n in old if n["type"] == "MISSED")
    assert missed_n["can_respond"] is False  # 이제 답할 필요 없음
    r = client.post(f"/api/notifications/{missed_n['id']}/respond", json={"response": "IN_PROGRESS"}, headers=s.headers)
    assert r.json()["code"] == "NO_LONGER_NEEDED"

    # 새 담당자가 늦게 제출 → 대신 완료
    client.put(f"{_base(project)}/{t['id']}/page", json={"content": "대신 정리했어요"}, headers=h.headers)
    assert client.post(f"{_base(project)}/{t['id']}/submit", headers=h.headers).status_code == 200
    flags = {(f.type, f.user_id) for f in db.scalars(select(TaskFlag).where(TaskFlag.task_id == t["id"]))}
    assert ("REASSIGNED", s.id) in flags and ("COVERED", h.id) in flags
    # 재배정 기록은 지울 수 없음 (영구 표시)
    assert db.scalar(select(TaskFlag.cleared_at).where(TaskFlag.type == "REASSIGNED")) is None


def test_reassign_errors(client, project, people):
    t = _task(client, project, people)
    s, lead = people["seoyeon"], people["minjun"]
    url = f"{_base(project)}/{t['id']}/reassign"
    assert client.post(url, json={"from_user_id": s.id, "to_user_id": s.id}, headers=lead.headers).json()["code"] == "SAME_PERSON"
    assert client.post(url, json={"from_user_id": s.id, "to_user_id": people["outsider"].id}, headers=lead.headers).status_code == 404
    two = _task(client, project, people, assignees=[s.id, people["hyunwoo"].id])
    res = client.post(f"{_base(project)}/{two['id']}/reassign", json={"from_user_id": s.id, "to_user_id": people["hyunwoo"].id}, headers=lead.headers)
    assert res.json()["code"] == "ALREADY_ASSIGNEE"


# ---------- 내 알림 목록 ----------

def test_read_and_counts(client, project, people):
    _missed_task(client, project, people)
    _missed_task(client, project, people)
    s = people["seoyeon"]
    assert client.get("/api/notifications/unread-count", headers=s.headers).json() == {"unread": 2}
    first = _mine(client, s)[0]
    assert client.post(f"/api/notifications/{first['id']}/read", headers=s.headers).status_code == 204
    assert client.get("/api/notifications/unread-count", headers=s.headers).json() == {"unread": 1}
    assert len(_mine(client, s, unread_only="true")) == 1
    assert client.post("/api/notifications/read-all", headers=s.headers).json() == {"unread": 0}
    # 남의 알림은 못 건드림
    assert client.post(f"/api/notifications/{first['id']}/read", headers=people["hyunwoo"].headers).status_code == 404
    assert client.get("/api/notifications", headers=people["hyunwoo"].headers).json() == []


def test_mail_failure_does_not_lose_notification(client, project, people, monkeypatch, db):
    def boom(*a, **k):
        raise OSError("SMTP down")

    monkeypatch.setattr("app.services.notifications.send_email", boom)
    _missed_task(client, project, people)
    assert db.scalar(select(Notification.type)) == "MISSED"


# ---------- 담당자 없음 (PR #21 리뷰 참고) ----------

def test_leader_learns_when_member_leaves_or_withdraws(client, project, people):
    s, h, lead = people["seoyeon"], people["hyunwoo"], people["minjun"]
    t1 = _task(client, project, people)  # 서연 혼자
    t2 = _task(client, project, people, assignees=[h.id])  # 현우 혼자
    both = _task(client, project, people, assignees=[s.id, h.id])  # 둘이 같이

    assert client.post(f"/api/projects/{project['id']}/leave", headers=s.headers).status_code == 204
    got = _mine(client, lead)
    assert [n["type"] for n in got] == ["UNASSIGNED"]  # 같이 하던 작업은 현우가 남아서 알림 없음
    assert "프로젝트에서 나가서" in got[0]["message"] and got[0]["task"]["id"] == t1["id"]

    assert client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=h.headers).status_code == 204
    msgs = [n["message"] for n in _mine(client, lead) if n["type"] == "UNASSIGNED"]
    assert len(msgs) == 3 and any("탈퇴해서" in m for m in msgs)

    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert sorted((a["kind"], a["task"]["id"]) for a in att) == sorted(
        [("NO_ASSIGNEE", t1["id"]), ("NO_ASSIGNEE", t2["id"]), ("NO_ASSIGNEE", both["id"])]
    )
    # 조장이 담당자를 다시 정하면 사라짐
    client.patch(f"{_base(project)}/{t1['id']}", json={"assignee_ids": [lead.id]}, headers=lead.headers)
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert t1["id"] not in [a["task"]["id"] for a in att]


def test_kick_shows_in_banner_without_extra_notification(client, project, people):
    lead = people["minjun"]
    t = _task(client, project, people)
    client.delete(f"/api/projects/{project['id']}/members/{people['seoyeon'].id}", headers=lead.headers)
    assert _mine(client, lead) == []  # 조장이 직접 했으니 알림은 없음
    att = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert [(a["kind"], a["task"]["id"], a["user"]["name"]) for a in att] == [("NO_ASSIGNEE", t["id"], "서연")]


# ---------- PR #22 리뷰 반영 ----------

@pytest.fixture
def mails(monkeypatch):
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr("app.services.notifications.send_email", lambda to, subject, body: sent.append((to, subject)))
    return sent


def test_no_checkin_for_task_created_after_halfway(client, project, people, db):
    """점검 시각이 지난 뒤에 만든 작업에는 '절반이 지났어요'를 보내지 않음 (리뷰 1)."""
    from app.models import Task

    t = _task(client, project, people)
    point = checkin_point(db.get(Task, t["id"]))
    db.execute(text("UPDATE tasks SET created_at = :c WHERE id = :i"), {"c": point + timedelta(minutes=1), "i": t["id"]})
    db.commit()
    assert run_alert_cycle(point + timedelta(minutes=2)).checkins == 0


def test_mail_only_after_commit_and_no_repeat(client, project, people, monkeypatch, mails, db):
    """단계 중간에 실패하면 알림과 메일 둘 다 안 나가고, 다음 주기에 한 번만 (리뷰 2)."""
    from app.services import notifications as svc

    t = _task(client, project, people, days=0)
    run_judgment_cycle(now=_due(t) + timedelta(minutes=1))  # 여기서 MISSED 알림·메일 1통
    assert [s for _, s in mails] == [f"[팀온] '{t['title']}' 미제출 안내"]
    mails.clear()
    db.execute(text("DELETE FROM notifications"))
    db.commit()

    original = svc._send_missed

    def broken(db_, now):
        original(db_, now)  # 알림을 만들고 메일을 예약한 뒤
        raise RuntimeError("중간에 실패")  # rollback

    monkeypatch.setattr(svc, "_send_missed", broken)
    run_alert_cycle(_due(t) + timedelta(minutes=2))
    assert mails == [] and db.execute(text("SELECT count(*) FROM notifications")).scalar() == 0

    monkeypatch.setattr(svc, "_send_missed", original)
    run_alert_cycle(_due(t) + timedelta(minutes=3))
    run_alert_cycle(_due(t) + timedelta(minutes=4))
    assert len(mails) == 1  # 한 번만


def test_mail_only_for_important_types(client, project, people, mails, db):
    """메일은 미제출·조장 알림·재배정만, 중간 점검·도움 요청은 앱 알림만 (리뷰 참고)."""
    from app.models import Task

    t = _task(client, project, people)
    run_alert_cycle(checkin_point(db.get(Task, t["id"])) + timedelta(minutes=1))
    assert mails == [] and _mine(client, people["seoyeon"])[0]["type"] == "CHECKIN"

    m = _missed_task(client, project, people)
    n = next(x for x in _mine(client, people["seoyeon"]) if x["type"] == "MISSED")
    client.post(f"/api/notifications/{n['id']}/respond", json={"response": "HELP"}, headers=people["seoyeon"].headers)
    assert [s for _, s in mails] == [f"[팀온] '{m['title']}' 미제출 안내"]
    client.post(f"{_base(project)}/{m['id']}/reassign", json={"from_user_id": people["seoyeon"].id, "to_user_id": people["hyunwoo"].id}, headers=people["minjun"].headers)
    assert mails[-1] == ("hyunwoo@example.com", f"[팀온] '{m['title']}' 담당이 됐어요")


def test_dismiss_extension_and_no_assignee_by_key(client, project, people):
    """연장 요청·담당자 없음도 '확인했어요'로 내릴 수 있음 (리뷰 3)."""
    s, lead = people["seoyeon"], people["minjun"]
    t = _missed_task(client, project, people)
    n = _mine(client, s)[0]
    want = (today_kst() + timedelta(days=2)).isoformat()
    client.post(f"/api/notifications/{n['id']}/respond", json={"response": "EXTEND", "requested_due_date": want}, headers=s.headers)
    other = _task(client, project, people, assignees=[people["hyunwoo"].id])
    client.delete(f"/api/projects/{project['id']}/members/{people['hyunwoo'].id}", headers=lead.headers)

    url = f"/api/projects/{project['id']}/attention"
    att = client.get(url, headers=lead.headers).json()
    assert {a["kind"] for a in att} == {"EXTENSION_REQUESTED", "NO_ASSIGNEE"} and all(a["key"] for a in att)
    for a in att:
        assert client.post(f"{url}/dismiss", json={"key": a["key"]}, headers=s.headers).status_code == 403
        assert client.post(f"{url}/dismiss", json={"key": a["key"]}, headers=lead.headers).status_code == 204
    assert client.get(url, headers=lead.headers).json() == []
    assert client.post(f"{url}/dismiss", json={"key": "EXT:999999"}, headers=lead.headers).status_code == 404
    assert t["id"] != other["id"]


def test_dismiss_flag_by_key(client, project, people):
    s, lead = people["seoyeon"], people["minjun"]
    _missed_task(client, project, people)
    n = _mine(client, s)[0]
    client.post(f"/api/notifications/{n['id']}/respond", json={"response": "HELP"}, headers=s.headers)
    url = f"/api/projects/{project['id']}/attention"
    key = client.get(url, headers=lead.headers).json()[0]["key"]
    assert key.startswith("FLAG:")
    assert client.post(f"{url}/dismiss", json={"key": key}, headers=lead.headers).status_code == 204
    assert client.get(url, headers=lead.headers).json() == []


def test_once_insert_survives_prepared_statements(client, project, people, db):
    """같은 연결에서 6번 넘게 넣어도 '한 번만' 처리가 계속 됨.
    psycopg는 5번째부터 prepared statement를 써서, 조건이 바인드 값이면 부분 인덱스를 못 찾아 실패했음 (11/11)."""
    from app.models import Task
    from app.services.notifications import notify

    tasks = [_task(client, project, people) for _ in range(8)]
    for t in tasks:
        task = db.get(Task, t["id"])
        assert notify(db, user_id=people["seoyeon"].id, task=task, type="MISSED", message="x") is not None
        assert notify(db, user_id=people["seoyeon"].id, task=task, type="MISSED", message="x") is None
    db.commit()
    assert db.execute(text("SELECT count(*) FROM notifications")).scalar() == 8
