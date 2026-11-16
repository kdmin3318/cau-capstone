"""인준 #33(작업 상세 항목별 편집 + 가입 AI 동의)에서 백엔드에 부탁한 것, 동민 #33 리뷰(작업별 최근 활동)."""

from tests.conftest import auth_header, login, verify
from tests.test_tasks import _base, _days

# ---------- 가입 때 AI 동의 ----------

def test_signup_saves_ai_consent_in_the_same_request(client):
    """가입과 동의를 따로 부르면 가입만 되고 동의 저장이 실패할 수 있어서, 가입 API에서 함께 저장."""
    res = client.post("/api/auth/signup", json={"email": "a@example.com", "password": "password123", "name": "에이",
                                               "llm_consent": True})
    assert res.status_code == 201, res.text
    assert res.json()["user"]["llm_consent_at"] is not None
    # 안 보내면 지금처럼 동의 없음 (예전 화면과 호환)
    res = client.post("/api/auth/signup", json={"email": "b@example.com", "password": "password123", "name": "비"})
    assert res.json()["user"]["llm_consent_at"] is None


def test_withdrawn_consent_stays_after_reload(client):
    """프로필에서 철회한 뒤 새로고침(다시 불러오기·다시 로그인)해도 철회 상태 유지."""
    body = client.post("/api/auth/signup", json={"email": "c@example.com", "password": "password123", "name": "씨",
                                                "llm_consent": True}).json()
    h = auth_header(body["access_token"])
    verify(client, "c@example.com", body["access_token"])
    assert client.put("/api/users/me/llm-consent", json={"agree": False}, headers=h).json()["llm_consent_at"] is None
    assert client.get("/api/users/me", headers=h).json()["llm_consent_at"] is None
    again = login(client, "c@example.com").json()
    assert again["user"]["llm_consent_at"] is None
    # 다시 동의하면 다시 저장
    assert client.put("/api/users/me/llm-consent", json={"agree": True}, headers=h).json()["llm_consent_at"] is not None


# ---------- 작업 상세: 항목별 저장 ----------

def _task(client, project, people):
    """민준(조장)이 만들고 서연이 담당. 시작일·마감·조건·설명이 다 있는 작업."""
    res = client.post(_base(project), json={
        "title": "자료조사", "description": "경쟁 서비스", "assignee_ids": [people["seoyeon"].id],
        "start_date": _days(1), "due_date": _days(5), "completion_criteria": ["서비스 3개", "출처 링크"],
    }, headers=people["minjun"].headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_saving_one_field_keeps_the_others(client, project, people):
    t = _task(client, project, people)
    url = f"{_base(project)}/{t['id']}"
    lead, s = people["minjun"].headers, people["seoyeon"].headers
    keep = ("title", "description", "start_date", "due_date", "completion_criteria")

    # 담당자만
    after = client.patch(url, json={"assignee_ids": [people["seoyeon"].id, people["hyunwoo"].id]}, headers=lead).json()
    assert {a["user_id"] for a in after["assignees"]} == {people["seoyeon"].id, people["hyunwoo"].id}
    assert all(after[k] == t[k] for k in keep)
    # 기간 중 시작일만 (담당자인 팀원도 가능)
    after = client.patch(url, json={"start_date": _days(2)}, headers=s).json()
    assert after["start_date"] == _days(2) and after["due_date"] == t["due_date"]
    assert after["completion_criteria"] == t["completion_criteria"] and len(after["assignees"]) == 2
    # 완료 조건만
    after = client.patch(url, json={"completion_criteria": ["서비스 3개", "출처 링크", "요약 3줄"]}, headers=s).json()
    assert after["completion_criteria"][-1] == "요약 3줄"
    assert after["start_date"] == _days(2) and after["due_date"] == t["due_date"] and after["description"] == "경쟁 서비스"


def test_member_can_move_start_but_only_leader_moves_due(client, project, people):
    t = _task(client, project, people)
    url = f"{_base(project)}/{t['id']}"
    s = people["seoyeon"].headers
    assert client.patch(url, json={"start_date": _days(0)}, headers=s).status_code == 200
    res = client.patch(url, json={"due_date": _days(7)}, headers=s)
    assert res.status_code == 403 and res.json()["message"] == "마감은 조장만 바꿀 수 있어요."
    # 시작일과 마감을 함께 보내도 마감 때문에 전부 거절 (시작일만 바뀌지 않음)
    res = client.patch(url, json={"start_date": _days(1), "due_date": _days(7)}, headers=s)
    assert res.status_code == 403
    assert client.get(url, headers=s).json()["start_date"] == _days(0)
    # 마감과 같은 값을 다시 보내는 건 괜찮음 (화면이 기간을 통째로 보낼 때)
    assert client.patch(url, json={"start_date": _days(1), "due_date": t["due_date"]}, headers=s).status_code == 200
    assert client.patch(url, json={"due_date": _days(7)}, headers=people["minjun"].headers).json()["due_date"] == _days(7)


# ---------- 작업별 최근 활동 (동민 #33 리뷰) ----------

def test_activity_for_one_task_even_when_others_are_busy(client, project, people):
    p = f"/api/projects/{project['id']}"
    lead = people["minjun"].headers
    mine = _task(client, project, people)
    client.post(f"{_base(project)}/{mine['id']}/comments", json={"body": "내 작업 댓글"}, headers=lead)
    other = _task(client, project, people)
    for i in range(25):  # 다른 작업 활동이 많아서 전체 최신 20개 안에 내 작업이 없음
        client.post(f"{_base(project)}/{other['id']}/comments", json={"body": f"다른 {i}"}, headers=lead)
    everything = client.get(f"{p}/activity", params={"limit": 20}, headers=lead).json()
    assert all((i["task"] or {}).get("id") != mine["id"] for i in everything)

    items = client.get(f"{p}/activity", params={"task_id": mine["id"], "limit": 20}, headers=lead).json()
    assert items and {i["task"]["id"] for i in items} == {mine["id"]}
    assert {i["type"] for i in items} == {"TASK_CREATED", "COMMENT_ADDED"}  # 멤버 들어옴·나감은 안 섞임

    # 종류로 거르기 (여러 번 보내기)
    only = client.get(f"{p}/activity", params={"task_id": mine["id"], "type": ["COMMENT_ADDED"]}, headers=lead).json()
    assert [i["type"] for i in only] == ["COMMENT_ADDED"]
    two = client.get(f"{p}/activity", params=[("type", "TASK_CREATED"), ("type", "MEMBER_JOINED")], headers=lead).json()
    assert {i["type"] for i in two} == {"TASK_CREATED", "MEMBER_JOINED"}
    # 다른 팀 작업·모르는 종류
    res = client.get(f"{p}/activity", params={"task_id": 999999}, headers=lead)
    assert res.status_code == 404 and res.json()["code"] == "TASK_NOT_FOUND"
    res = client.get(f"{p}/activity", params={"type": "NOPE"}, headers=lead)
    assert res.status_code == 422 and res.json()["code"] == "INVALID_ACTIVITY_TYPE"
