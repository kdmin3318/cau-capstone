from sqlalchemy import select, text

from app.models import TeamMember
from app.services.projects import INVITE_ALPHABET


# ---------- 만들기 ----------

def test_create_project_makes_me_leader(client, people):
    res = client.post("/api/projects", json={"name": "  리트리버 팀 ", "description": " 캡스톤 "}, headers=people["minjun"].headers)
    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "리트리버 팀"
    assert body["description"] == "캡스톤"
    assert body["my_role"] == "LEADER"
    assert body["member_count"] == 1
    assert body["members"] == [{"user_id": people["minjun"].id, "name": "민준", "role": "LEADER", "contact_hours": None, "bio": None}]
    assert body["progress"] == {"done": 0, "total": 0, "percent": 0}
    code = body["invite_code"]
    assert len(code) == 8 and set(code) <= set(INVITE_ALPHABET)


def test_create_project_validation(client, people):
    h = people["minjun"].headers
    res = client.post("/api/projects", json={"name": "가" * 61}, headers=h)
    assert res.status_code == 422
    assert res.json()["errors"][0]["field"] == "name"
    assert client.post("/api/projects", json={"name": "   "}, headers=h).status_code == 422
    assert client.post("/api/projects", json={"name": "a", "description": "가" * 301}, headers=h).status_code == 422
    # 소개는 선택, 빈 칸이면 null
    assert client.post("/api/projects", json={"name": "a", "description": "  "}, headers=h).json()["description"] is None


def test_create_project_requires_login(client):
    assert client.post("/api/projects", json={"name": "a"}).status_code == 401


def test_invite_codes_are_unique(client, people):
    codes = {
        client.post("/api/projects", json={"name": f"p{i}"}, headers=people["minjun"].headers).json()["invite_code"]
        for i in range(20)
    }
    assert len(codes) == 20


def test_invite_code_collision_retries(client, people, monkeypatch):
    """초대 코드가 겹치면 다시 뽑아서 저장."""
    from app.services import projects as svc

    first = client.post("/api/projects", json={"name": "p1"}, headers=people["minjun"].headers).json()["invite_code"]
    codes = iter([first, "ZZZZZZZZ"])
    monkeypatch.setattr(svc, "new_invite_code", lambda: next(codes))
    res = client.post("/api/projects", json={"name": "p2"}, headers=people["minjun"].headers)
    assert res.status_code == 201
    assert res.json()["invite_code"] == "ZZZZZZZZ"


# ---------- 참여 ----------

def test_join_with_code(client, people):
    created = client.post("/api/projects", json={"name": "p"}, headers=people["minjun"].headers).json()
    code = created["invite_code"]
    res = client.post("/api/projects/join", json={"invite_code": f" {code[:4].lower()} {code[4:]} "}, headers=people["seoyeon"].headers)
    assert res.status_code == 200
    body = res.json()
    assert body["joined"] is True
    assert body["project"]["id"] == created["id"]
    assert body["project"]["my_role"] == "MEMBER"
    assert body["project"]["member_count"] == 2


def test_join_twice_is_fine(client, project, people):
    res = client.post("/api/projects/join", json={"invite_code": project["invite_code"]}, headers=people["seoyeon"].headers)
    assert res.status_code == 200
    assert res.json()["joined"] is False
    assert res.json()["project"]["member_count"] == 3


def test_leader_joining_own_project_stays_leader(client, project, people):
    res = client.post("/api/projects/join", json={"invite_code": project["invite_code"]}, headers=people["minjun"].headers)
    assert res.json() == {**res.json(), "joined": False}
    assert res.json()["project"]["my_role"] == "LEADER"


def test_join_wrong_code(client, people):
    res = client.post("/api/projects/join", json={"invite_code": "NOPE1234"}, headers=people["seoyeon"].headers)
    assert res.status_code == 404
    assert res.json()["code"] == "INVITE_CODE_INVALID"


def test_member_who_left_can_rejoin(client, project, people, db):
    db.execute(text("UPDATE team_members SET left_at = now() WHERE user_id = :u"), {"u": people["seoyeon"].id})
    db.commit()
    assert client.get(f"/api/projects/{project['id']}", headers=people["seoyeon"].headers).status_code == 403
    res = client.post("/api/projects/join", json={"invite_code": project["invite_code"]}, headers=people["seoyeon"].headers)
    assert res.json()["joined"] is True
    assert client.get(f"/api/projects/{project['id']}", headers=people["seoyeon"].headers).status_code == 200


# ---------- 목록 ----------

def test_list_only_my_projects(client, project, people):
    client.post("/api/projects", json={"name": "다른 팀"}, headers=people["outsider"].headers)
    mine = client.get("/api/projects", headers=people["seoyeon"].headers).json()
    assert [p["name"] for p in mine] == ["리트리버 팀"]
    assert mine[0]["my_role"] == "MEMBER"
    assert mine[0]["member_count"] == 3
    assert client.get("/api/projects", headers=people["outsider"].headers).json()[0]["name"] == "다른 팀"


def test_list_empty(client, people):
    assert client.get("/api/projects", headers=people["outsider"].headers).json() == []


# ---------- 팀 홈 ----------

def test_project_home_for_leader_and_member(client, project, people):
    pid = project["id"]
    leader = client.get(f"/api/projects/{pid}", headers=people["minjun"].headers).json()
    assert leader["invite_code"] == project["invite_code"]
    assert [m["name"] for m in leader["members"]] == ["민준", "서연", "현우"]
    assert leader["members"][0]["role"] == "LEADER"

    member = client.get(f"/api/projects/{pid}", headers=people["seoyeon"].headers).json()
    assert member["my_role"] == "MEMBER"
    assert member["invite_code"] is None  # 초대는 조장만


def test_non_member_gets_403(client, project, people):
    res = client.get(f"/api/projects/{project['id']}", headers=people["outsider"].headers)
    assert res.status_code == 403
    assert res.json()["code"] == "NOT_PROJECT_MEMBER"


def test_missing_project_404(client, people):
    res = client.get("/api/projects/99999", headers=people["minjun"].headers)
    assert res.status_code == 404
    assert res.json()["code"] == "PROJECT_NOT_FOUND"


def test_db_allows_only_one_leader(client, project, db):
    try:
        db.execute(text("UPDATE team_members SET role = 'LEADER'"))
        db.commit()
        raised = False
    except Exception:
        db.rollback()
        raised = True
    assert raised
    assert db.scalar(select(TeamMember).where(TeamMember.role == "LEADER")) is not None
