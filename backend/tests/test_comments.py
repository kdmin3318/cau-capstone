"""작업 댓글 (설계서 3.14)."""

from sqlalchemy import text

from tests.test_tasks import _base, _create


def _url(project, task, tail=""):
    return f"{_base(project)}/{task['id']}/comments{tail}"


def _post(client, project, task, who, body):
    return client.post(_url(project, task), json={"body": body}, headers=who.headers)


def test_any_member_can_comment_and_list_is_oldest_first(client, project, people):
    t = _create(client, project, people["minjun"], assignee_ids=[people["hyunwoo"].id]).json()
    r1 = _post(client, project, t, people["seoyeon"], "  가격대는 공식 홈페이지 기준으로 맞추자  ")
    assert r1.status_code == 201, r1.text
    c1 = r1.json()
    assert c1["body"] == "가격대는 공식 홈페이지 기준으로 맞추자"  # 앞뒤 공백 지움
    assert c1["author"] == {"user_id": people["seoyeon"].id, "name": "서연", "withdrawn": False}
    assert c1["can_edit"] and c1["can_delete"] and not c1["deleted"]
    _post(client, project, t, people["minjun"], "10/18까지 초안 보면 좋겠어")

    res = client.get(_url(project, t), headers=people["hyunwoo"].headers)
    assert res.status_code == 200
    body = res.json()
    assert [c["author"]["name"] for c in body] == ["서연", "민준"]
    assert body[0]["can_edit"] is False and body[0]["can_delete"] is False  # 현우가 보면


def test_comment_count_in_task_list_and_detail(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    _post(client, project, t, people["seoyeon"], "a")
    _post(client, project, t, people["hyunwoo"], "b")
    assert client.get(_base(project), headers=people["minjun"].headers).json()[0]["comment_count"] == 2
    assert client.get(f"{_base(project)}/{t['id']}", headers=people["minjun"].headers).json()["comment_count"] == 2


def test_edit_only_by_author(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    c = _post(client, project, t, people["seoyeon"], "처음").json()
    assert client.patch(_url(project, t, f"/{c['id']}"), json={"body": "x"}, headers=people["minjun"].headers).status_code == 403
    res = client.patch(_url(project, t, f"/{c['id']}"), json={"body": "고침"}, headers=people["seoyeon"].headers)
    assert res.status_code == 200
    assert res.json()["body"] == "고침" and res.json()["edited_at"] is not None


def test_delete_by_author_or_leader_leaves_placeholder(client, project, people, db):
    t = _create(client, project, people["minjun"]).json()
    c1 = _post(client, project, t, people["seoyeon"], "지울 댓글").json()
    c2 = _post(client, project, t, people["hyunwoo"], "조장이 지울 댓글").json()
    # 다른 팀원은 못 지움
    assert client.delete(_url(project, t, f"/{c1['id']}"), headers=people["hyunwoo"].headers).status_code == 403
    assert client.delete(_url(project, t, f"/{c1['id']}"), headers=people["seoyeon"].headers).status_code == 204
    assert client.delete(_url(project, t, f"/{c2['id']}"), headers=people["minjun"].headers).status_code == 204
    # 두 번 지우거나 지운 걸 고치면 404
    assert client.delete(_url(project, t, f"/{c1['id']}"), headers=people["seoyeon"].headers).status_code == 404
    assert client.patch(_url(project, t, f"/{c1['id']}"), json={"body": "x"}, headers=people["seoyeon"].headers).status_code == 404

    listed = client.get(_url(project, t), headers=people["seoyeon"].headers).json()
    assert [(c["deleted"], c["body"]) for c in listed] == [(True, None), (True, None)]
    assert client.get(_base(project), headers=people["minjun"].headers).json()[0]["comment_count"] == 0
    assert db.execute(text("SELECT count(*) FROM task_comments")).scalar() == 2  # 행은 남음


def test_validation(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    assert _post(client, project, t, people["seoyeon"], "   ").status_code == 422
    assert _post(client, project, t, people["seoyeon"], "가" * 2001).status_code == 422
    assert _post(client, project, t, people["seoyeon"], "가" * 2000).status_code == 201


def test_outsider_and_wrong_task(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    c = _post(client, project, t, people["seoyeon"], "a").json()
    assert client.get(_url(project, t), headers=people["outsider"].headers).status_code == 403
    assert _post(client, project, t, people["outsider"], "a").status_code == 403
    # 다른 작업 주소로 같은 댓글을 건드리면 404
    t2 = _create(client, project, people["minjun"]).json()
    res = client.delete(_url(project, t2, f"/{c['id']}"), headers=people["seoyeon"].headers)
    assert res.status_code == 404 and res.json()["code"] == "COMMENT_NOT_FOUND"
    # 삭제된 작업에는 댓글 못 씀
    client.delete(f"{_base(project)}/{t['id']}", headers=people["minjun"].headers)
    assert _post(client, project, t, people["seoyeon"], "a").json()["code"] == "TASK_NOT_FOUND"


# ---------- PR #9 리뷰 반영 ----------

def test_nul_character_is_422_not_500(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    res = _post(client, project, t, people["seoyeon"], "안녕\u0000하세요")
    assert res.status_code == 422
    assert res.json()["errors"][0]["field"] == "body"
    # 같은 문제가 있던 다른 입력도 공통으로 막힘: 본문 저장, 작업명, 완료 조건, 프로젝트 이름, 가입 이름
    page = client.put(f"{_base(project)}/{t['id']}/page", json={"content": "a\u0000"}, headers=people["minjun"].headers)
    assert page.status_code == 422
    assert _create(client, project, people["minjun"], title="a\u0000b").status_code == 422
    assert _create(client, project, people["minjun"], completion_criteria=["ok", "x\u0000"]).status_code == 422
    assert client.post("/api/projects", json={"name": "팀\u0000"}, headers=people["minjun"].headers).status_code == 422
    res = client.post("/api/auth/signup", json={"email": "nul@example.com", "password": "password123", "name": "a\u0000"})
    assert res.status_code == 422


def test_too_long_rejected_by_schema(client, project, people):
    t = _create(client, project, people["minjun"]).json()
    res = _post(client, project, t, people["seoyeon"], "가" * 100_000)
    assert res.status_code == 422
    assert res.json()["errors"][0]["message"] == "2000자 이하로 입력해 주세요."


def test_comment_waits_for_task_delete_lock(client, project, people, db):
    """작업 삭제가 진행 중(행 잠금)이면 댓글은 기다렸다가, 삭제가 끝나면 404."""
    import threading

    t = _create(client, project, people["minjun"]).json()
    db.execute(text("SELECT id FROM tasks WHERE id = :id FOR UPDATE"), {"id": t["id"]})  # 삭제 트랜잭션 흉내
    result = {}

    def comment():
        result["res"] = _post(client, project, t, people["seoyeon"], "늦은 댓글")

    th = threading.Thread(target=comment)
    th.start()
    th.join(timeout=1)
    assert th.is_alive()  # 잠금 때문에 기다리는 중
    db.execute(text("UPDATE tasks SET deleted_at = now() WHERE id = :id"), {"id": t["id"]})
    db.commit()
    th.join(timeout=10)
    assert result["res"].status_code == 404
    assert db.execute(text("SELECT count(*) FROM task_comments")).scalar() == 0


def test_edited_and_deleted_use_db_clock(client, project, people, db):
    t = _create(client, project, people["minjun"]).json()
    c = _post(client, project, t, people["seoyeon"], "처음").json()
    client.patch(_url(project, t, f"/{c['id']}"), json={"body": "고침"}, headers=people["seoyeon"].headers)
    client.delete(_url(project, t, f"/{c['id']}"), headers=people["seoyeon"].headers)
    row = db.execute(text("SELECT created_at <= edited_at, edited_at <= deleted_at FROM task_comments")).one()
    assert row == (True, True)
