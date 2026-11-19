"""작업 추가·조회·수정·삭제, 본문·링크·완료하기 (10/12 팀원C 작업 목록)."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.core.time import KST, today_kst
from app.models import Submission, TaskEditLog, TaskStatusLog


def _base(project) -> str:
    return f"/api/projects/{project['id']}/tasks"


def _days(n: int) -> str:
    return (today_kst() + timedelta(days=n)).isoformat()


def _create(client, project, who, **overrides):
    body = {"title": "자료조사", "assignee_ids": [who.id], "due_date": _days(3)}
    body.update(overrides)
    return client.post(_base(project), json=body, headers=who.headers)


@pytest.fixture
def task(client, project, people):
    """민준(조장)이 만들고 서연이 담당인 작업."""
    res = _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id])
    assert res.status_code == 201, res.text
    return res.json()


def _move_due_to_past(db, task_id: int, days_ago: int = 1):
    """마감이 지난 상황 만들기 (API로는 과거 마감을 못 넣으므로 DB를 직접 수정)."""
    d = today_kst() - timedelta(days=days_ago)
    db.execute(
        text("UPDATE tasks SET start_date = :d, due_at = :due WHERE id = :id"),
        {"d": d - timedelta(days=1), "due": datetime.combine(d, datetime.max.time(), KST).replace(microsecond=0), "id": task_id},
    )
    db.commit()


# ---------- 추가 ----------

def test_create_task_defaults(client, project, people):
    res = _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id, people["hyunwoo"].id])
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "NOT_STARTED"
    assert body["start_date"] == today_kst().isoformat()  # 비우면 오늘
    assert body["due_date"] == _days(3)
    due_at = datetime.fromisoformat(body["due_at"]).astimezone(KST)
    assert (due_at.hour, due_at.minute, due_at.second) == (23, 59, 59)
    assert [a["name"] for a in body["assignees"]] == ["서연", "현우"]
    assert body["created_by"]["name"] == "민준"
    assert body["page"] == {"content": "", "version": 0, "last_saved_at": None, "last_edited_by": None}
    assert body["links"] == [] and body["flags"] == []
    # 조장이지만 담당자가 아니라 본문은 못 고침 (기본 설정: 담당자만)
    assert body["permissions"] == {
        "can_edit": True, "can_edit_due": True, "can_delete": True, "can_edit_body": False, "can_submit": False,
    }


def test_create_task_writes_status_log(client, project, people, db):
    task_id = _create(client, project, people["minjun"]).json()["id"]
    logs = db.scalars(select(TaskStatusLog).where(TaskStatusLog.task_id == task_id)).all()
    assert [(l.from_status, l.to_status, l.reason) for l in logs] == [(None, "NOT_STARTED", "CREATED")]


def test_create_task_required_fields(client, project, people):
    res = client.post(_base(project), json={"title": "  "}, headers=people["minjun"].headers)
    assert res.status_code == 422
    fields = {e["field"] for e in res.json()["errors"]}
    assert {"title", "assignee_ids", "due_date"} <= fields


def test_create_task_needs_at_least_one_assignee(client, project, people):
    res = _create(client, project, people["minjun"], assignee_ids=[])
    assert res.status_code == 422
    assert res.json()["errors"][0]["field"] == "assignee_ids"


def test_create_task_assignee_must_be_member(client, project, people):
    res = _create(client, project, people["minjun"], assignee_ids=[people["outsider"].id])
    assert res.status_code == 422
    assert res.json()["errors"][0] == {"field": "assignee_ids", "message": "프로젝트 멤버만 담당자로 지정할 수 있어요."}


def test_create_task_start_after_due_rejected(client, project, people):
    res = _create(client, project, people["minjun"], start_date=_days(5), due_date=_days(3))
    assert res.status_code == 422
    assert res.json()["errors"][0]["field"] == "due_date"


def test_create_task_due_in_past_rejected(client, project, people):
    res = _create(client, project, people["minjun"], start_date=_days(-3), due_date=_days(-1))
    assert res.status_code == 422
    assert "오늘" in res.json()["errors"][0]["message"]


def test_create_task_due_today_ok(client, project, people):
    assert _create(client, project, people["minjun"], due_date=_days(0)).status_code == 201


def test_any_member_can_create_task(client, project, people):
    res = _create(client, project, people["hyunwoo"])
    assert res.status_code == 201
    assert res.json()["permissions"]["can_delete"] is True  # 만든 사람


def test_outsider_cannot_touch_tasks(client, project, people, task):
    h = people["outsider"].headers
    assert client.get(_base(project), headers=h).status_code == 403
    assert client.get(f"{_base(project)}/{task['id']}", headers=h).status_code == 403
    assert _create(client, project, people["outsider"]).status_code == 403
    assert client.get(_base(project), headers=h).json()["code"] == "NOT_PROJECT_MEMBER"


def test_duplicate_assignees_are_merged(client, project, people):
    sid = people["seoyeon"].id
    res = _create(client, project, people["minjun"], assignee_ids=[sid, sid])
    assert len(res.json()["assignees"]) == 1


def test_completion_criteria_blank_lines_ignored(client, project, people):
    res = _create(client, project, people["minjun"], completion_criteria=["  브랜드 5개 ", "", "   ", "출처 링크"])
    assert res.json()["completion_criteria"] == ["브랜드 5개", "출처 링크"]


# ---------- 목록 ----------

def test_list_tasks_filters_by_visible_range(client, project, people):
    m = people["minjun"]
    _create(client, project, m, title="이번 주", start_date=_days(0), due_date=_days(2))
    _create(client, project, m, title="다음 달", start_date=_days(30), due_date=_days(35))
    _create(client, project, m, title="길게", start_date=_days(1), due_date=_days(40))

    res = client.get(_base(project), params={"from": _days(0), "to": _days(13)}, headers=m.headers)
    assert res.status_code == 200
    assert [t["title"] for t in res.json()] == ["이번 주", "길게"]  # 마감 순

    all_titles = [t["title"] for t in client.get(_base(project), headers=m.headers).json()]
    assert all_titles == ["이번 주", "다음 달", "길게"]


def test_list_tasks_summary_fields(client, project, people, task):
    item = client.get(_base(project), headers=people["hyunwoo"].headers).json()[0]
    assert item["assignees"] == [{"user_id": people["seoyeon"].id, "name": "서연", "withdrawn": False}]
    assert item["status"] == "NOT_STARTED"
    assert {"start_date", "due_date", "due_at", "flags", "created_by"} <= item.keys()


def test_list_tasks_bad_range(client, project, people):
    res = client.get(_base(project), params={"from": _days(5), "to": _days(1)}, headers=people["minjun"].headers)
    assert res.status_code == 422


def test_task_of_other_project_is_not_found(client, project, people, task):
    other = client.post("/api/projects", json={"name": "다른 팀"}, headers=people["seoyeon"].headers).json()
    res = client.get(f"/api/projects/{other['id']}/tasks/{task['id']}", headers=people["seoyeon"].headers)
    assert res.status_code == 404
    assert res.json()["code"] == "TASK_NOT_FOUND"


# ---------- 수정 ----------

def test_assignee_can_edit_title_and_log_is_written(client, project, people, task, db):
    url = f"{_base(project)}/{task['id']}"
    res = client.patch(url, json={"title": "경쟁 브랜드 자료조사"}, headers=people["seoyeon"].headers)
    assert res.status_code == 200, res.text
    assert res.json()["title"] == "경쟁 브랜드 자료조사"
    logs = db.scalars(select(TaskEditLog).where(TaskEditLog.task_id == task["id"])).all()
    assert [(l.field, l.old_value, l.new_value) for l in logs] == [("TITLE", "자료조사", "경쟁 브랜드 자료조사")]


def test_unchanged_fields_are_not_logged(client, project, people, task, db):
    url = f"{_base(project)}/{task['id']}"
    client.patch(url, json={"title": "자료조사", "due_date": task["due_date"]}, headers=people["seoyeon"].headers)
    assert db.scalars(select(TaskEditLog)).all() == []


def test_non_assignee_member_cannot_edit(client, project, people, task):
    res = client.patch(f"{_base(project)}/{task['id']}", json={"title": "x"}, headers=people["hyunwoo"].headers)
    assert res.status_code == 403
    assert res.json()["code"] == "FORBIDDEN"


def test_only_leader_can_change_due(client, project, people, task):
    url = f"{_base(project)}/{task['id']}"
    res = client.patch(url, json={"due_date": _days(5)}, headers=people["seoyeon"].headers)
    assert res.status_code == 403
    assert res.json()["message"] == "마감은 조장만 바꿀 수 있어요."
    res = client.patch(url, json={"due_date": _days(5)}, headers=people["minjun"].headers)
    assert res.status_code == 200
    assert res.json()["due_date"] == _days(5)


def test_start_date_cannot_go_after_due(client, project, people, task):
    res = client.patch(f"{_base(project)}/{task['id']}", json={"start_date": _days(10)}, headers=people["seoyeon"].headers)
    assert res.status_code == 422


def test_explicit_null_rejected(client, project, people, task):
    url = f"{_base(project)}/{task['id']}"
    for field in ("title", "assignee_ids", "due_date"):
        assert client.patch(url, json={field: None}, headers=people["minjun"].headers).status_code == 422


def test_replace_assignees(client, project, people, task, db):
    url = f"{_base(project)}/{task['id']}"
    res = client.patch(url, json={"assignee_ids": [people["hyunwoo"].id]}, headers=people["minjun"].headers)
    assert res.status_code == 200
    assert [a["name"] for a in res.json()["assignees"]] == ["현우"]
    rows = db.execute(text("SELECT user_id, status, end_reason, start_reason FROM task_assignees ORDER BY id")).all()
    assert rows == [
        (people["seoyeon"].id, "ENDED", "REMOVED", "INITIAL"),
        (people["hyunwoo"].id, "ACTIVE", None, "ADDED"),
    ]
    # 빠진 서연은 이제 수정 권한 없음
    assert client.patch(url, json={"title": "x"}, headers=people["seoyeon"].headers).status_code == 403


def test_assignees_cannot_be_emptied_or_outsider(client, project, people, task):
    url = f"{_base(project)}/{task['id']}"
    assert client.patch(url, json={"assignee_ids": []}, headers=people["minjun"].headers).status_code == 422
    res = client.patch(url, json={"assignee_ids": [people["outsider"].id]}, headers=people["minjun"].headers)
    assert res.status_code == 422


# ---------- 삭제 ----------

def test_delete_by_leader(client, project, people, task, db):
    url = f"{_base(project)}/{task['id']}"
    assert client.delete(url, headers=people["minjun"].headers).status_code == 204
    assert client.get(url, headers=people["minjun"].headers).status_code == 404
    assert client.get(_base(project), headers=people["minjun"].headers).json() == []
    # 실제 행은 남아 있음
    assert db.execute(text("SELECT deleted_at IS NOT NULL FROM tasks")).scalar() is True


def test_delete_by_creator_but_not_by_assignee(client, project, people):
    t = _create(client, project, people["hyunwoo"], assignee_ids=[people["seoyeon"].id]).json()
    url = f"{_base(project)}/{t['id']}"
    assert client.delete(url, headers=people["seoyeon"].headers).status_code == 403
    assert client.delete(url, headers=people["hyunwoo"].headers).status_code == 204


# ---------- 본문 ----------

def test_first_save_moves_to_drafting(client, project, people, task, db):
    url = f"{_base(project)}/{task['id']}/page"
    res = client.put(url, json={"content": "# 브랜드 A\n2~5만 원대", "base_version": 0}, headers=people["seoyeon"].headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "DRAFTING"
    assert body["page"]["version"] == 1
    assert body["page"]["last_edited_by"]["name"] == "서연"
    detail = client.get(f"{_base(project)}/{task['id']}", headers=people["hyunwoo"].headers).json()
    assert detail["page"]["content"] == "# 브랜드 A\n2~5만 원대"
    reasons = db.scalars(select(TaskStatusLog.reason).where(TaskStatusLog.task_id == task["id"]).order_by(TaskStatusLog.id)).all()
    assert reasons == ["CREATED", "DRAFT_SAVED"]


def test_whitespace_only_save_stays_not_started(client, project, people, task):
    res = client.put(f"{_base(project)}/{task['id']}/page", json={"content": "  \n "}, headers=people["seoyeon"].headers)
    assert res.json()["status"] == "NOT_STARTED"


def test_same_content_does_not_bump_version(client, project, people, task):
    url = f"{_base(project)}/{task['id']}/page"
    h = people["seoyeon"].headers
    client.put(url, json={"content": "a"}, headers=h)
    assert client.put(url, json={"content": "a"}, headers=h).json()["page"]["version"] == 1


def test_version_conflict(client, project, people):
    t = _create(client, project, people["minjun"], assignee_ids=[people["seoyeon"].id, people["hyunwoo"].id]).json()
    url = f"{_base(project)}/{t['id']}/page"
    assert client.put(url, json={"content": "서연 글", "base_version": 0}, headers=people["seoyeon"].headers).status_code == 200
    res = client.put(url, json={"content": "현우 글", "base_version": 0}, headers=people["hyunwoo"].headers)
    assert res.status_code == 409
    assert res.json()["code"] == "VERSION_CONFLICT"


def test_non_assignee_cannot_edit_body(client, project, people, task):
    res = client.put(f"{_base(project)}/{task['id']}/page", json={"content": "x"}, headers=people["minjun"].headers)
    assert res.status_code == 403


def test_members_setting_lets_anyone_edit_body(client, project, people, task, monkeypatch, settings):
    monkeypatch.setattr(settings, "TASK_BODY_EDITORS", "members")
    res = client.put(f"{_base(project)}/{task['id']}/page", json={"content": "x"}, headers=people["hyunwoo"].headers)
    assert res.status_code == 200
    detail = client.get(f"{_base(project)}/{task['id']}", headers=people["hyunwoo"].headers).json()
    assert detail["permissions"]["can_edit_body"] is True


# ---------- 링크 ----------

def test_add_and_delete_link(client, project, people, task):
    base = f"{_base(project)}/{task['id']}/links"
    h = people["seoyeon"].headers
    res = client.post(base, json={"url": "https://docs.google.com/x", "title": "비교표"}, headers=h)
    assert res.status_code == 201, res.text
    link = res.json()
    assert link["title"] == "비교표" and link["created_by"]["name"] == "서연"

    detail = client.get(f"{_base(project)}/{task['id']}", headers=h).json()
    assert detail["status"] == "DRAFTING"  # 링크도 내용으로 침
    assert [l["url"] for l in detail["links"]] == ["https://docs.google.com/x"]

    assert client.delete(f"{base}/{link['id']}", headers=h).status_code == 204
    assert client.delete(f"{base}/{link['id']}", headers=h).status_code == 404
    assert client.get(f"{_base(project)}/{task['id']}", headers=h).json()["links"] == []


@pytest.mark.parametrize("url", ["javascript:alert(1)", "ftp://x.com/a", "docs.google.com", "https://"])
def test_link_must_be_http(client, project, people, task, url):
    res = client.post(f"{_base(project)}/{task['id']}/links", json={"url": url}, headers=people["seoyeon"].headers)
    assert res.status_code == 422


# ---------- 완료하기 ----------

def test_submit_needs_content(client, project, people, task):
    res = client.post(f"{_base(project)}/{task['id']}/submit", headers=people["seoyeon"].headers)
    assert res.status_code == 400
    assert res.json()["code"] == "NO_CONTENT"


def test_submit_copies_content(client, project, people, task, db):
    base = f"{_base(project)}/{task['id']}"
    h = people["seoyeon"].headers
    client.put(f"{base}/page", json={"content": "초안"}, headers=h)
    client.post(f"{base}/links", json={"url": "https://a.com"}, headers=h)
    res = client.post(f"{base}/submit", headers=h)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "SUBMITTED"
    assert body["flags"] == []
    assert body["last_submitted_at"] is not None

    sub = db.scalar(select(Submission))
    assert sub.content_snapshot == "초안"
    assert sub.kind == "MANUAL" and sub.is_late is False
    assert len(sub.attachment_ids) == 1

    assert client.post(f"{base}/submit", headers=h).json()["code"] == "ALREADY_SUBMITTED"


def test_edit_after_submit_before_due_goes_back_to_drafting(client, project, people, task):
    base = f"{_base(project)}/{task['id']}"
    h = people["seoyeon"].headers
    client.put(f"{base}/page", json={"content": "초안"}, headers=h)
    client.post(f"{base}/submit", headers=h)
    res = client.put(f"{base}/page", json={"content": "초안 고침"}, headers=h)
    assert res.json()["status"] == "DRAFTING"


def test_non_assignee_cannot_submit(client, project, people, task):
    client.put(f"{_base(project)}/{task['id']}/page", json={"content": "a"}, headers=people["seoyeon"].headers)
    assert client.post(f"{_base(project)}/{task['id']}/submit", headers=people["hyunwoo"].headers).status_code == 403


# ---------- 마감 후 (API 호출 때 판정이 먼저 일어남) ----------

def test_after_due_without_content_becomes_missed_then_late_submit(client, project, people, task, db):
    _move_due_to_past(db, task["id"])
    base = f"{_base(project)}/{task['id']}"
    h = people["seoyeon"].headers

    # 판정 전에 저장해도 마감 시점 기준(내용 없음)으로 먼저 판정 → 미제출, 수정해도 상태 그대로
    res = client.put(f"{base}/page", json={"content": "늦게 씀"}, headers=h)
    assert res.json()["status"] == "MISSED"

    res = client.post(f"{base}/submit", headers=h)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "SUBMITTED"
    assert body["flags"] == ["LATE"]
    assert db.scalar(select(Submission.is_late)) is True


def test_due_extension_reopens_missed_task(client, project, people, task, db):
    _move_due_to_past(db, task["id"])
    base = f"{_base(project)}/{task['id']}"
    # 조장이 마감을 미래로 바꾸면 판정이 풀리고 다시 진행
    client.get(base, headers=people["minjun"].headers)
    res = client.patch(base, json={"due_date": _days(2)}, headers=people["minjun"].headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "NOT_STARTED"
    assert body["judged_at"] is None
