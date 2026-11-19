"""계정: 이메일 인증, 로그인 실패 제한, 로그아웃, 내 프로필, 비밀번호 바꾸기, 탈퇴."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from tests.conftest import VERIFY_CODES, auth_header, login, signup, verify


def _signup(client, email="new@example.com", name="새내기"):
    res = signup(client, email=email, name=name)
    assert res.status_code == 201, res.text
    return res.json()


# ---------- 이메일 인증 ----------

def test_signup_sends_code_and_blocks_projects_until_verified(client):
    body = _signup(client)
    h = auth_header(body["access_token"])
    assert body["user"]["email_verified"] is False
    assert len(VERIFY_CODES["new@example.com"]) == 6

    res = client.post("/api/projects", json={"name": "팀"}, headers=h)
    assert res.status_code == 403 and res.json()["code"] == "EMAIL_NOT_VERIFIED"
    res = client.post("/api/projects/join", json={"invite_code": "ABCDEFGH"}, headers=h)
    assert res.json()["code"] == "EMAIL_NOT_VERIFIED"
    # 내 정보는 볼 수 있어야 화면이 '인증해 주세요'를 띄움
    assert client.get("/api/users/me", headers=h).json()["email_verified"] is False

    res = verify(client, "new@example.com", body["access_token"])
    assert res.status_code == 200 and res.json()["email_verified"] is True
    assert client.post("/api/projects", json={"name": "팀"}, headers=h).status_code == 201
    # 두 번 인증해도 그대로 성공
    assert verify(client, "new@example.com", body["access_token"]).status_code == 200


def test_wrong_code_counts_down_then_expires(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_VERIFY_MAX_ATTEMPTS", 3)
    h = auth_header(_signup(client)["access_token"])
    real = VERIFY_CODES["new@example.com"]
    wrong = "000000" if real != "000000" else "111111"

    r1 = client.post("/api/auth/email-verification/confirm", json={"code": wrong}, headers=h)
    assert r1.status_code == 400 and r1.json()["code"] == "CODE_INVALID" and "2번" in r1.json()["message"]
    client.post("/api/auth/email-verification/confirm", json={"code": wrong}, headers=h)
    r3 = client.post("/api/auth/email-verification/confirm", json={"code": wrong}, headers=h)
    assert r3.json()["code"] == "CODE_EXPIRED"
    # 맞는 코드도 이제는 안 됨 → 다시 받아야 함
    r4 = client.post("/api/auth/email-verification/confirm", json={"code": real}, headers=h)
    assert r4.json()["code"] == "CODE_EXPIRED"


def test_code_format_is_checked(client):
    h = auth_header(_signup(client)["access_token"])
    res = client.post("/api/auth/email-verification/confirm", json={"code": "12ab56"}, headers=h)
    assert res.status_code == 422


def test_resend_waits_and_old_code_stops_working(client, db):
    body = _signup(client)
    h = auth_header(body["access_token"])
    first = VERIFY_CODES["new@example.com"]

    res = client.post("/api/auth/email-verification/resend", headers=h)
    assert res.status_code == 429 and res.json()["code"] == "TOO_SOON"

    db.execute(text("UPDATE email_verification_codes SET created_at = now() - interval '2 minutes'"))
    db.commit()
    assert client.post("/api/auth/email-verification/resend", headers=h).status_code == 200
    second = VERIFY_CODES["new@example.com"]
    if first != second:
        res = client.post("/api/auth/email-verification/confirm", json={"code": first}, headers=h)
        assert res.status_code == 400
    assert client.post("/api/auth/email-verification/confirm", json={"code": second}, headers=h).status_code == 200
    assert client.post("/api/auth/email-verification/resend", headers=h).json()["code"] == "ALREADY_VERIFIED"


def test_expired_code(client, db):
    h = auth_header(_signup(client)["access_token"])
    db.execute(text("UPDATE email_verification_codes SET expires_at = now() - interval '1 second'"))
    db.commit()
    res = client.post(
        "/api/auth/email-verification/confirm", json={"code": VERIFY_CODES["new@example.com"]}, headers=h
    )
    assert res.json()["code"] == "CODE_EXPIRED"


def test_unverified_squatter_does_not_block_real_owner(client, db, settings):
    """남의 이메일로 가입만 해 두고 인증 안 한 계정: 인증 유효 시간이 지나면 진짜 주인이 가입 가능."""
    squatter = _signup(client, email="owner@example.com", name="가짜")
    assert signup(client, email="owner@example.com", name="진짜").json()["code"] == "EMAIL_TAKEN"

    db.execute(
        text("UPDATE users SET created_at = now() - make_interval(mins => :m) WHERE email = 'owner@example.com'"),
        {"m": settings.EMAIL_VERIFY_EXPIRE_MINUTES + 1},
    )
    db.commit()
    res = signup(client, email="owner@example.com", name="진짜")
    assert res.status_code == 201 and res.json()["user"]["name"] == "진짜"
    # 예전 미인증 계정의 토큰은 더 못 씀
    assert client.get("/api/users/me", headers=auth_header(squatter["access_token"])).status_code == 401


def test_verified_account_is_never_replaced(client, db):
    _signup(client, email="me@example.com")
    db.execute(text("UPDATE users SET created_at = now() - interval '30 days', email_verified_at = now()"))
    db.commit()
    assert signup(client, email="me@example.com").json()["code"] == "EMAIL_TAKEN"


def test_mail_failure_does_not_fail_signup(client, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("SMTP down")

    monkeypatch.setattr("app.services.auth.send_verification_email", boom)
    res = signup(client, email="x@example.com")
    assert res.status_code == 201  # 가입은 되고, 화면에서 '코드 다시 받기'로 재시도


def test_verification_can_be_turned_off(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", False)
    body = _signup(client)
    assert body["user"]["email_verified"] is True
    assert "new@example.com" not in VERIFY_CODES
    assert client.post("/api/projects", json={"name": "팀"}, headers=auth_header(body["access_token"])).status_code == 201


def test_code_is_not_stored_in_plain_text(client, db):
    _signup(client)
    stored = db.execute(text("SELECT code_hash FROM email_verification_codes")).scalar()
    assert stored != VERIFY_CODES["new@example.com"] and len(stored) == 64


# ---------- 로그인 실패 제한 ----------

def test_login_locks_after_repeated_failures(client, db, settings, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    _signup(client, email="junho@example.com")
    for _ in range(2):
        assert login(client, password="wrong-pass1").status_code == 401
    assert login(client, password="password123").status_code == 200  # 성공하면 횟수 초기화
    for _ in range(3):
        assert login(client, password="wrong-pass1").status_code == 401
    res = login(client, password="password123")  # 맞는 비밀번호도 잠금 동안은 막힘
    assert res.status_code == 429 and res.json()["code"] == "LOGIN_LOCKED" and "분 뒤" in res.json()["message"]

    db.execute(text("UPDATE users SET locked_until = now() - interval '1 second'"))
    db.commit()
    assert login(client, password="password123").status_code == 200


def test_unknown_email_is_not_locked_or_revealed(client):
    for _ in range(7):
        res = login(client, email="nobody@example.com", password="whatever1")
        assert res.status_code == 401 and res.json()["code"] == "INVALID_CREDENTIALS"


# ---------- 로그아웃 ----------

def test_logout_revokes_token(client):
    body = _signup(client)
    h = auth_header(body["access_token"])
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/users/me", headers=h).status_code == 401
    # 다시 로그인하면 새 토큰으로 사용 가능
    token = login(client, email="new@example.com").json()["access_token"]
    assert client.get("/api/users/me", headers=auth_header(token)).status_code == 200


# ---------- 내 프로필 ----------

def test_profile_update_only_sent_fields(client, people):
    h = people["seoyeon"].headers
    me = client.get("/api/users/me", headers=h).json()
    assert me["contact_hours"] is None and me["bio"] is None and me["completed_task_count"] == 0

    res = client.patch(
        "/api/users/me", json={"contact_hours": " 평일 10:00 - 22:00 ", "bio": "빠른 공유 좋아해요"}, headers=h
    )
    assert res.status_code == 200, res.text
    assert res.json()["contact_hours"] == "평일 10:00 - 22:00" and res.json()["name"] == "서연"

    res = client.patch("/api/users/me", json={"name": "김서연", "bio": ""}, headers=h).json()
    assert res["name"] == "김서연" and res["bio"] is None and res["contact_hours"] == "평일 10:00 - 22:00"
    # 이름 null은 '안 바꿈', 빈 이름은 거절
    assert client.patch("/api/users/me", json={"name": None}, headers=h).json()["name"] == "김서연"
    assert client.patch("/api/users/me", json={"name": "  "}, headers=h).status_code == 422
    assert client.patch("/api/users/me", json={"bio": "가" * 201}, headers=h).status_code == 422


def test_completed_task_count(client, people, project):
    base = f"/api/projects/{project['id']}/tasks"
    h = people["seoyeon"].headers
    sid = people["seoyeon"].id
    due = (datetime.now(UTC) + timedelta(days=3)).date().isoformat()
    start = datetime.now(UTC).date().isoformat()
    ids = []
    for title in ("자료조사", "발표", "회의록"):
        r = client.post(
            base,
            json={"title": title, "assignee_ids": [sid], "start_date": start, "due_date": due},
            headers=people["minjun"].headers,
        )
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    for tid in ids[:2]:
        client.put(f"{base}/{tid}/page", json={"content": "내용"}, headers=h)
        assert client.post(f"{base}/{tid}/submit", headers=h).status_code == 200
    client.delete(f"{base}/{ids[1]}", headers=people["minjun"].headers)  # 지운 작업은 빼기
    assert client.get("/api/users/me", headers=h).json()["completed_task_count"] == 1


# ---------- 비밀번호 바꾸기 ----------

def test_change_password(client):
    body = _signup(client)
    old = auth_header(body["access_token"])
    res = client.put(
        "/api/users/me/password", json={"current_password": "wrong", "new_password": "newpass123"}, headers=old
    )
    assert res.status_code == 400 and res.json()["code"] == "WRONG_PASSWORD"

    res = client.put(
        "/api/users/me/password", json={"current_password": "password123", "new_password": "newpass123"}, headers=old
    )
    assert res.status_code == 200
    new = auth_header(res.json()["access_token"])
    assert client.get("/api/users/me", headers=old).status_code == 401  # 다른 기기는 로그아웃
    assert client.get("/api/users/me", headers=new).status_code == 200
    assert login(client, email="new@example.com", password="newpass123").status_code == 200
    # 비밀번호 규칙은 가입과 같음
    res = client.put(
        "/api/users/me/password", json={"current_password": "newpass123", "new_password": "short"}, headers=new
    )
    assert res.status_code == 422


# ---------- 탈퇴 ----------

def test_withdraw_member_keeps_team(client, people, project, db):
    h = people["seoyeon"].headers
    assert client.request("DELETE", "/api/users/me", json={"password": "wrong"}, headers=h).json()["code"] == "WRONG_PASSWORD"
    assert client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=h).status_code == 204
    assert client.get("/api/users/me", headers=h).status_code == 401
    assert login(client, email="seoyeon@example.com").status_code == 401

    # 팀은 그대로, 서연만 빠짐
    detail = client.get(f"/api/projects/{project['id']}", headers=people["minjun"].headers).json()
    assert {m["name"] for m in detail["members"]} == {"민준", "현우"}
    # 같은 이메일로 새로 가입 가능
    assert signup(client, email="seoyeon@example.com", name="서연").status_code == 201


def test_leader_must_transfer_before_withdraw(client, people, project):
    res = client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=people["minjun"].headers)
    assert res.status_code == 409 and res.json()["code"] == "LEADER_MUST_TRANSFER"
    assert "리트리버 팀" in res.json()["message"]


def test_withdraw_deletes_only_solo_projects(client, people, project):
    solo = client.post("/api/projects", json={"name": "혼자"}, headers=people["hyunwoo"].headers).json()
    assert client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=people["hyunwoo"].headers).status_code == 204
    # 혼자 쓰던 프로젝트는 지워지고, 함께 쓰던 팀은 남음
    h = people["minjun"].headers
    assert client.get(f"/api/projects/{project['id']}", headers=h).status_code == 200
    solo_row = client.get(f"/api/projects/{solo['id']}", headers=h)
    assert solo_row.status_code == 404


def test_password_reset_unlocks_login(client, settings, monkeypatch, sent_emails):
    """잠금 안내대로 비밀번호를 재설정하면 새 비밀번호로 바로 로그인 (PR #20 리뷰)."""
    from tests.test_password_reset import CONFIRM, REQUEST, token_from

    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    _signup(client, email="junho@example.com")
    for _ in range(3):
        login(client, password="wrong-pass1")
    assert login(client, password="password123").json()["code"] == "LOGIN_LOCKED"

    client.post(REQUEST, json={"email": "junho@example.com"})
    res = client.post(CONFIRM, json={"token": token_from(sent_emails[-1]), "new_password": "newpass1234"})
    assert res.status_code in (200, 204), res.text
    assert login(client, password="newpass1234").status_code == 200


def test_resignup_keeps_old_account_but_marks_it_withdrawn(client, people, project):
    """11/16 회의 '탈퇴한 이메일로 다시 가입하면 계정이 2개 생겨요': 새 계정이 생기고 예전 기록은 예전 계정 그대로인 건
    10/12에 정한 동작. 같은 이름 둘을 화면에서 구분할 수 있게 예전 계정에 withdrawn 표시."""
    from tests.test_tasks import _base, _create

    s, lead = people["seoyeon"], people["minjun"]
    task = _create(client, project, lead, title="자료조사", assignee_ids=[lead.id]).json()
    client.post(f"{_base(project)}/{task['id']}/comments", json={"body": "예전 계정 댓글"}, headers=s.headers)
    client.request("DELETE", "/api/users/me", json={"password": "password123"}, headers=s.headers)
    new = signup(client, email="seoyeon@example.com", name="서연").json()["user"]
    assert new["id"] != s.id

    [c] = client.get(f"{_base(project)}/{task['id']}/comments", headers=lead.headers).json()
    assert c["author"] == {"user_id": s.id, "name": "서연", "withdrawn": True}
    assert client.get(f"{_base(project)}/{task['id']}", headers=lead.headers).json()["assignees"][0]["withdrawn"] is False
