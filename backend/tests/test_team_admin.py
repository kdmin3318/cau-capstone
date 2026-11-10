"""팀 관리(수정·삭제·초대 코드·조장 넘기기·내보내기·나가기)와 팀 파일 목록·최근 활동."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text


def _p(project):
    return f"/api/projects/{project['id']}"


def _task(client, project, who, assignee_ids, title="자료조사"):
    today = datetime.now(UTC).date()
    res = client.post(
        f"{_p(project)}/tasks",
        json={
            "title": title,
            "assignee_ids": assignee_ids,
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=3)).isoformat(),
        },
        headers=who.headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------- 프로젝트 수정·삭제 ----------

def test_leader_updates_project(client, people, project):
    res = client.patch(_p(project), json={"name": " 리트리버 ", "description": "캡스톤 2학기"}, headers=people["minjun"].headers)
    assert res.status_code == 200 and res.json()["name"] == "리트리버" and res.json()["description"] == "캡스톤 2학기"
    res = client.patch(_p(project), json={"description": ""}, headers=people["minjun"].headers)
    assert res.json()["description"] is None and res.json()["name"] == "리트리버"
    assert client.patch(_p(project), json={"name": " "}, headers=people["minjun"].headers).status_code == 422

    res = client.patch(_p(project), json={"name": "해킹"}, headers=people["seoyeon"].headers)
    assert res.status_code == 403 and res.json()["code"] == "LEADER_ONLY"


def test_delete_project_needs_exact_name(client, people, project):
    h = people["minjun"].headers
    res = client.request("DELETE", _p(project), json={"confirm_name": "리트리버"}, headers=h)
    assert res.status_code == 400 and res.json()["code"] == "CONFIRM_NAME_MISMATCH"
    res = client.request("DELETE", _p(project), json={"confirm_name": "리트리버 팀"}, headers=people["seoyeon"].headers)
    assert res.status_code == 403
    assert client.request("DELETE", _p(project), json={"confirm_name": "리트리버 팀"}, headers=h).status_code == 204
    assert client.get(_p(project), headers=people["seoyeon"].headers).status_code == 404
    assert client.get("/api/projects", headers=people["seoyeon"].headers).json() == []


def test_regenerate_invite_code(client, people, project):
    old = project["invite_code"]
    res = client.post(f"{_p(project)}/invite-code", headers=people["minjun"].headers)
    assert res.status_code == 200
    new = res.json()["invite_code"]
    assert new != old and len(new) == 8
    h = people["outsider"].headers
    assert client.post("/api/projects/join", json={"invite_code": old}, headers=h).status_code == 404
    assert client.post("/api/projects/join", json={"invite_code": new}, headers=h).status_code == 200
    assert client.post(f"{_p(project)}/invite-code", headers=people["seoyeon"].headers).status_code == 403


# ---------- 조장 넘기기 ----------

def test_transfer_leader(client, people, project):
    res = client.post(f"{_p(project)}/leader", json={"user_id": people["seoyeon"].id}, headers=people["minjun"].headers)
    assert res.status_code == 200
    assert res.json()["my_role"] == "MEMBER" and res.json()["invite_code"] is None  # 이제 팀원이라 코드 안 보임
    roles = {m["name"]: m["role"] for m in res.json()["members"]}
    assert roles == {"서연": "LEADER", "민준": "MEMBER", "현우": "MEMBER"}
    # 예전 조장은 이제 조장 기능 못 씀, 새 조장은 됨
    assert client.post(f"{_p(project)}/invite-code", headers=people["minjun"].headers).status_code == 403
    assert client.post(f"{_p(project)}/invite-code", headers=people["seoyeon"].headers).status_code == 200


def test_transfer_leader_errors(client, people, project):
    h = people["minjun"].headers
    assert client.post(f"{_p(project)}/leader", json={"user_id": people["minjun"].id}, headers=h).json()["code"] == "ALREADY_LEADER"
    res = client.post(f"{_p(project)}/leader", json={"user_id": people["outsider"].id}, headers=h)
    assert res.status_code == 404 and res.json()["code"] == "MEMBER_NOT_FOUND"
    res = client.post(f"{_p(project)}/leader", json={"user_id": people["hyunwoo"].id}, headers=people["seoyeon"].headers)
    assert res.status_code == 403


# ---------- 내보내기·나가기 ----------

def test_remove_member_releases_open_tasks_only(client, people, project, db):
    s, h = people["seoyeon"], people["hyunwoo"]
    open_task = _task(client, project, people["minjun"], [s.id, h.id], "같이 하는 작업")
    solo_task = _task(client, project, people["minjun"], [s.id], "서연 혼자")
    done_task = _task(client, project, people["minjun"], [s.id], "끝난 작업")
    base = f"{_p(project)}/tasks"
    client.put(f"{base}/{done_task['id']}/page", json={"content": "끝"}, headers=s.headers)
    assert client.post(f"{base}/{done_task['id']}/submit", headers=s.headers).status_code == 200

    res = client.delete(f"{_p(project)}/members/{s.id}", headers=people["minjun"].headers)
    assert res.status_code == 200 and res.json()["released_task_count"] == 2

    assert client.get(_p(project), headers=s.headers).status_code == 403  # 더 못 들어옴
    lead = people["minjun"].headers
    assert [a["user_id"] for a in client.get(f"{base}/{open_task['id']}", headers=lead).json()["assignees"]] == [h.id]
    assert client.get(f"{base}/{solo_task['id']}", headers=lead).json()["assignees"] == []
    # 끝난 작업의 담당 기록은 남음 (기여 기록)
    assert [a["user_id"] for a in client.get(f"{base}/{done_task['id']}", headers=lead).json()["assignees"]] == [s.id]
    reason = db.execute(text("SELECT DISTINCT end_reason FROM task_assignees WHERE status = 'ENDED'")).scalars().all()
    assert reason == ["REMOVED"]


def test_remove_member_errors(client, people, project):
    lead = people["minjun"].headers
    assert client.delete(f"{_p(project)}/members/{people['minjun'].id}", headers=lead).json()["code"] == "CANNOT_REMOVE_SELF"
    assert client.delete(f"{_p(project)}/members/{people['outsider'].id}", headers=lead).status_code == 404
    res = client.delete(f"{_p(project)}/members/{people['hyunwoo'].id}", headers=people["seoyeon"].headers)
    assert res.status_code == 403 and res.json()["code"] == "LEADER_ONLY"


def test_member_leaves_and_can_rejoin(client, people, project):
    s = people["seoyeon"]
    t = _task(client, project, people["minjun"], [s.id])
    assert client.post(f"{_p(project)}/leave", headers=s.headers).status_code == 204
    assert client.get(_p(project), headers=s.headers).status_code == 403
    detail = client.get(f"{_p(project)}/tasks/{t['id']}", headers=people["minjun"].headers).json()
    assert detail["assignees"] == []
    # 초대 코드로 다시 들어오면 팀원으로 (예전 담당은 자동으로 돌아오지 않음)
    r = client.post("/api/projects/join", json={"invite_code": project["invite_code"]}, headers=s.headers)
    assert r.status_code == 200 and r.json()["joined"] is True


def test_leader_cannot_leave_with_members_but_last_person_deletes(client, people, project):
    lead = people["minjun"].headers
    res = client.post(f"{_p(project)}/leave", headers=lead)
    assert res.status_code == 409 and res.json()["code"] == "LEADER_MUST_TRANSFER"

    solo = client.post("/api/projects", json={"name": "혼자"}, headers=lead).json()
    assert client.post(f"/api/projects/{solo['id']}/leave", headers=lead).status_code == 204
    assert all(p["id"] != solo["id"] for p in client.get("/api/projects", headers=lead).json())


def test_members_show_profile(client, people, project):
    client.patch("/api/users/me", json={"contact_hours": "평일 저녁", "bio": "프론트 담당"}, headers=people["hyunwoo"].headers)
    members = {m["name"]: m for m in client.get(_p(project), headers=people["seoyeon"].headers).json()["members"]}
    assert members["현우"]["contact_hours"] == "평일 저녁" and members["현우"]["bio"] == "프론트 담당"
    assert members["서연"]["contact_hours"] is None


# ---------- 팀 파일 목록 ----------

def test_team_files(client, people, project, tmp_path, monkeypatch, settings):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    s = people["seoyeon"]
    t1 = _task(client, project, people["minjun"], [s.id], "발표")
    t2 = _task(client, project, people["minjun"], [s.id], "지울 작업")
    def up(t, name):
        return client.post(
            f"{_p(project)}/tasks/{t['id']}/files", files={"file": (name, b"hello", "text/plain")}, headers=s.headers
        ).json()

    f1 = up(t1, "대본.txt")
    f2 = up(t1, "메모.txt")
    up(t2, "사라질.txt")
    client.delete(f"{_p(project)}/tasks/{t1['id']}/files/{f2['id']}", headers=s.headers)
    client.delete(f"{_p(project)}/tasks/{t2['id']}", headers=people["minjun"].headers)

    files = client.get(f"{_p(project)}/files", headers=people["hyunwoo"].headers).json()
    assert [f["name"] for f in files] == ["대본.txt"]
    f = files[0]
    assert f["task"] == {"id": t1["id"], "title": "발표", "deleted": False}
    assert f["created_by"]["name"] == "서연" and f["size_bytes"] == 5 and f["readable"] is True
    dl = client.get("/api" + f["download_path"], headers=people["hyunwoo"].headers)
    assert dl.status_code == 200 and dl.content == b"hello" and f["id"] == f1["id"]
    assert client.get(f"{_p(project)}/files", headers=people["outsider"].headers).status_code == 403


# ---------- 최근 활동 ----------

def test_recent_activity(client, people, project):
    s = people["seoyeon"]
    t = _task(client, project, people["minjun"], [s.id], "회의록")
    base = f"{_p(project)}/tasks/{t['id']}"
    client.put(f"{base}/page", json={"content": "정리"}, headers=s.headers)
    client.post(f"{base}/comments", json={"body": "확인했어요\n고마워요"}, headers=people["hyunwoo"].headers)
    client.post(f"{base}/submit", headers=s.headers)
    client.delete(f"{_p(project)}/members/{people['hyunwoo'].id}", headers=people["minjun"].headers)

    items = client.get(f"{_p(project)}/activity", headers=s.headers).json()
    types = [i["type"] for i in items]
    assert types[0] == "MEMBER_LEFT"
    assert {"TASK_CREATED", "STATUS_CHANGED", "COMMENT_ADDED", "MEMBER_JOINED"} <= set(types)
    created = next(i for i in items if i["type"] == "TASK_CREATED")
    assert created["actor"]["name"] == "민준" and created["task"]["title"] == "회의록"
    comment = next(i for i in items if i["type"] == "COMMENT_ADDED")
    assert comment["detail"]["preview"] == "확인했어요 고마워요"
    # 최신순, 더 보기
    ats = [i["at"] for i in items]
    assert ats == sorted(ats, reverse=True)
    page = client.get(f"{_p(project)}/activity", params={"limit": 2}, headers=s.headers).json()
    more = client.get(f"{_p(project)}/activity", params={"limit": 2, "before": page[-1]["at"]}, headers=s.headers).json()
    assert len(page) == 2 and all(m["at"] < page[-1]["at"] for m in more)
    assert client.get(f"{_p(project)}/activity", headers=people["outsider"].headers).status_code == 403


def test_withdraw_releases_open_tasks(client, people, project, db):
    """탈퇴해도 끝나지 않은 작업의 담당이 빠짐 → 마감이 지나도 미제출 판정 안 됨 (PR #21 리뷰)."""
    from app.services.judgment import run_judgment_cycle

    s = people["seoyeon"]
    t = _task(client, project, people["minjun"], [s.id], "서연 혼자")
    assert client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=s.headers).status_code == 204

    detail = client.get(f"{_p(project)}/tasks/{t['id']}", headers=people["minjun"].headers).json()
    assert detail["assignees"] == []
    reason = db.execute(text("SELECT end_reason FROM task_assignees WHERE task_id = :t"), {"t": t["id"]}).scalar()
    assert reason == "MEMBER_LEFT"
    run_judgment_cycle(now=datetime.fromisoformat(t["due_at"]) + timedelta(minutes=1))
    assert client.get(f"{_p(project)}/tasks/{t['id']}", headers=people["minjun"].headers).json()["status"] == "NOT_STARTED"
