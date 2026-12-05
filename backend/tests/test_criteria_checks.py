# ruff: noqa: F811  (pytest 픽스처를 다른 테스트 파일에서 가져와서 씀)
"""완료 조건 체크 서버 저장 (12/4). AI 충족은 자동 체크, 사람이 직접 고칠 수 있고, 제출 뒤엔 체크로 상태가 정해짐."""

from tests.test_ai_check import (  # noqa: F401
    CRITERIA,
    GOOD,
    ScriptedClient,
    _submit,
    _url,
    _write,
    ai_task,
    use_client,
)


def _check(client, project, task, who, index, checked, criterion=None):
    return client.put(_url(project, task, f"/criteria-checks/{index}"),
                      json={"criterion": criterion or CRITERIA[index], "checked": checked}, headers=who.headers)


def _states(body):
    return [(c["checked"], c["state"], c["source"]) for c in body["criteria_checks"]]


def test_ai_met_is_checked_and_person_can_fix(client, project, people, ai_task, use_client, db):
    use_client(ScriptedClient(["MET", "NOT_MET", "UNDETERMINED"]))
    s = people["seoyeon"]
    _write(client, project, ai_task, s, GOOD)
    res = client.post(_url(project, ai_task, "/ai-check"), headers=s.headers)
    assert res.status_code == 200, res.text
    body = client.get(_url(project, ai_task), headers=s.headers).json()
    assert _states(body) == [(True, "CHECKED", "AI"), (False, "FAILED", "AI"), (False, "UNKNOWN", "AI")]
    res = _check(client, project, ai_task, s, 2, True)
    assert res.status_code == 200, res.text
    assert _states(res.json())[2] == (True, "CHECKED", "MANUAL")
    assert res.json()["status"] == "DRAFTING"  # 제출 전엔 상태 그대로


def test_person_check_wins_in_judgment(client, project, people, ai_task, use_client, db):
    use_client(ScriptedClient(["MET", "MET", "NOT_MET"]))
    s = people["seoyeon"]
    _write(client, project, ai_task, s, GOOD)
    assert _check(client, project, ai_task, s, 2, True).status_code == 200  # AI는 미충족이라 하지만 사람이 체크
    body = _submit(client, project, ai_task, s)
    assert body["status"] == "COMPLETED"  # 화면엔 '제출됨'


def test_after_submit_unchecking_makes_partial_and_back(client, project, people, ai_task, use_client, db):
    use_client(ScriptedClient(["MET", "MET", "MET"]))
    s = people["seoyeon"]
    _write(client, project, ai_task, s, GOOD)
    assert _submit(client, project, ai_task, s)["status"] == "COMPLETED"
    res = _check(client, project, ai_task, s, 1, False)
    assert res.json()["status"] == "SUBMITTED_PARTIAL"
    res = _check(client, project, ai_task, s, 1, True)
    assert res.json()["status"] == "COMPLETED"


def test_undetermined_left_stays_submitted_until_checked(client, project, people, ai_task, use_client, db):
    use_client(ScriptedClient(["MET", "MET", "MET"], quotes={2: "원문에 없는 문장"}))
    s = people["seoyeon"]
    _write(client, project, ai_task, s, GOOD)
    assert _submit(client, project, ai_task, s)["status"] == "SUBMITTED"  # 판단 불가는 잡지 않음
    assert _check(client, project, ai_task, s, 2, True).json()["status"] == "COMPLETED"


def test_changed_criterion_and_permissions(client, project, people, ai_task, use_client, db):
    use_client(ScriptedClient(["MET", "MET", "MET"]))
    s = people["seoyeon"]
    res = _check(client, project, ai_task, s, 0, True, criterion="예전 문구")
    assert res.status_code == 409 and res.json()["code"] == "CRITERIA_CHANGED"
    assert _check(client, project, ai_task, s, 9, True, criterion="없는 조건").status_code == 404
    others = [p for k, p in people.items() if k != "seoyeon"]
    assert any(_check(client, project, ai_task, p, 0, True).status_code == 403 for p in others)
    body = client.get(_url(project, ai_task), headers=others[0].headers).json()
    assert body["criteria_checks"] is None  # 담당자가 아니면 안 보임


def test_manual_check_shows_in_team_activity(client, project, people, ai_task, use_client, db):
    """12/4 동민: 직접 체크로 완료된 걸 조장이 활동 기록에서 볼 수 있어야 함."""
    use_client(ScriptedClient(["MET", "MET", "NOT_MET"]))
    s, lead = people["seoyeon"], people["minjun"]
    _write(client, project, ai_task, s, GOOD)
    assert _check(client, project, ai_task, s, 2, True).status_code == 200
    assert _submit(client, project, ai_task, s)["status"] == "COMPLETED"
    feed = client.get(f"/api/projects/{project['id']}/activity", headers=lead.headers).json()
    items = feed["items"] if isinstance(feed, dict) else feed
    checks = [a for a in items if a.get("detail", {}).get("key") == "criteria_check"]
    assert checks and checks[0]["detail"]["to"]["checked"] is True and checks[0]["detail"]["from"]["checked"] is False
    status = [a for a in items if a["type"] == "STATUS_CHANGED" and a["detail"].get("to") == "COMPLETED"]
    assert status and status[0]["detail"]["reason"] == "MANUAL_CORRECTION"
