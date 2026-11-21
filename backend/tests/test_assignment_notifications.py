"""11/21 동민 노션 'dev 테스트 0.5.0': 담당 지정 알림, 조장이 담당인 작업의 응답, 연장 요청 [승인]."""

from datetime import timedelta

from app.core.time import kst_date, today_kst
from tests.test_notifications import _mine, _missed_task
from tests.test_tasks import _base, _create


def _d(n: int) -> str:
    return (today_kst() + timedelta(days=n)).isoformat()


def _assigned(client, who):
    return [n for n in _mine(client, who) if n["type"] in ("ASSIGNED", "ASSIGNEE_REMOVED")]


# ---------- 담당 지정 알림 ----------

def test_assigned_by_someone_else_only(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    _create(client, project, lead, title="자료 조사", assignee_ids=[lead.id, s.id], start_date=_d(0), due_date=_d(3))
    [n] = _assigned(client, s)
    assert n["type"] == "ASSIGNED" and n["message"] == "민준님이 '자료 조사' 작업을 맡겼어요." and n["actor"]["name"] == "민준"
    assert _assigned(client, lead) == []  # 내가 나를 정하면 안 보냄
    _create(client, project, s, title="내 일", assignee_ids=[s.id], start_date=_d(0), due_date=_d(3))
    assert len(_assigned(client, s)) == 1


def test_plan_apply_sends_one_notification(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    body = {"phases": [{"name": "1단계", "tasks": [
        {"title": f"작업{i}", "due": _d(3), "owner": s.id, "conditions": ["a"]} for i in range(3)]}]}
    res = client.post(f"/api/projects/{project['id']}/initial-plan", json=body, headers=lead.headers)
    assert res.status_code in (200, 201), res.text
    [n] = _assigned(client, s)
    assert n["message"] == "민준님이 작업 3개를 맡겼어요: '작업0' 외 2개" and len(n["task_ids"]) == 3
    # 안 읽은 채로 또 맡기면 합침
    _create(client, project, lead, title="작업3", assignee_ids=[s.id], start_date=_d(0), due_date=_d(3))
    [n] = _assigned(client, s)
    assert n["message"].startswith("민준님이 작업 4개를 맡겼어요") and len(n["task_ids"]) == 4
    # 읽은 뒤면 새 알림
    client.post("/api/notifications/read-all", headers=s.headers)
    _create(client, project, lead, title="작업4", assignee_ids=[s.id], start_date=_d(0), due_date=_d(3))
    assert len(_assigned(client, s)) == 2


def test_removed_from_task(client, project, people):
    lead, s, h = people["minjun"], people["seoyeon"], people["hyunwoo"]
    t = _create(client, project, lead, title="발표 자료", assignee_ids=[s.id], start_date=_d(0), due_date=_d(3)).json()
    client.patch(f"{_base(project)}/{t['id']}", json={"assignee_ids": [h.id]}, headers=lead.headers)
    kinds = {n["type"]: n for n in _assigned(client, s)}
    assert kinds["ASSIGNEE_REMOVED"]["message"] == "민준님이 '발표 자료' 담당을 바꿨어요. 이제 맡지 않아도 돼요."
    assert _assigned(client, h)[0]["type"] == "ASSIGNED"


def test_failed_request_sends_nothing(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    res = _create(client, project, lead, title="x", assignee_ids=[s.id], start_date=_d(3), due_date=_d(1))
    assert res.status_code >= 400 and _assigned(client, s) == []


# ---------- 조장이 담당인 작업 ----------

def test_leader_task_shows_progress_and_change_due_only(client, project, people):
    lead = people["minjun"]
    t = _missed_task(client, project, people, assignees=[lead.id])
    n = next(x for x in _mine(client, lead) if x["type"] == "MISSED")
    assert n["options"] == ["IN_PROGRESS", "EXTEND"]
    url = f"/api/notifications/{n['id']}/respond"
    assert client.post(url, json={"response": "HELP"}, headers=lead.headers).json()["code"] == "LEADER_SELF_HELP"
    res = client.post(url, json={"response": "EXTEND", "requested_due_date": _d(2)}, headers=lead.headers)
    assert res.status_code == 200
    task = client.get(f"{_base(project)}/{t['id']}", headers=lead.headers).json()
    assert task["due_at"][:10] >= _d(1)[:10] and task["status"] != "MISSED"  # 바로 바뀌고 다시 열림
    assert [x for x in _mine(client, lead) if x["type"] == "EXTENSION_REQUESTED"] == []


def test_member_still_has_three_options(client, project, people):
    _missed_task(client, project, people)
    n = next(x for x in _mine(client, people["seoyeon"]) if x["type"] == "MISSED")
    assert n["options"] == ["IN_PROGRESS", "HELP", "EXTEND"]


# ---------- 연장 요청 [승인] ----------

def test_leader_approves_extension(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    t = _missed_task(client, project, people)
    n = next(x for x in _mine(client, s) if x["type"] == "MISSED")
    want = _d(2)
    client.post(f"/api/notifications/{n['id']}/respond", json={"response": "EXTEND", "requested_due_date": want},
                headers=s.headers)
    [att] = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    url = f"/api/projects/{project['id']}/attention/extension/approve"
    assert client.post(url, json={"key": att["key"]}, headers=s.headers).status_code == 403
    assert client.post(url, json={"key": att["key"]}, headers=lead.headers).status_code == 204
    task = client.get(f"{_base(project)}/{t['id']}", headers=lead.headers).json()
    assert kst_date(__import__("datetime").datetime.fromisoformat(task["due_at"])).isoformat() == want
    approved = [x for x in _mine(client, s) if x["type"] == "EXTENSION_APPROVED"]
    assert approved and approved[0]["message"].startswith("민준님이 '")
    assert client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json() == []
    again = client.post(url, json={"key": att["key"]}, headers=lead.headers)
    assert again.status_code == 409 and again.json()["code"] == "EXTENSION_NOT_NEEDED"
    assert client.post(url, json={"key": "EXT:99999"}, headers=lead.headers).status_code == 404
