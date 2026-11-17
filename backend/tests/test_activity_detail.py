"""최근 활동 상세 (11/17 인준): 작업 수정 전/후, 본문 수정 요약·버전, 댓글·파일·링크 추가/수정/삭제, 관련 기록."""

from datetime import timedelta

import pytest

from app.models import TaskPageRevision
from app.services import tasks as task_service
from tests.test_files import (  # noqa: F401  (_upload_dir는 fixture)
    _upload,
    _upload_dir,
    make_pdf,
)
from tests.test_records import _new
from tests.test_tasks import _base, _create, _days


def _feed(client, project, who, **params):
    return client.get(f"/api/projects/{project['id']}/activity", params=params, headers=who.headers).json()


@pytest.fixture
def task(client, project, people):
    lead = people["minjun"]
    return _create(client, project, lead, title="자료조사", assignee_ids=[people["seoyeon"].id],
                   start_date=_days(1), due_date=_days(5), completion_criteria=["서비스 3개"]).json()


def test_task_edits_show_before_and_after(client, project, people, task):
    lead, s, h = people["minjun"], people["seoyeon"], people["hyunwoo"]
    url = f"{_base(project)}/{task['id']}"
    client.patch(url, json={"assignee_ids": [h.id]}, headers=lead.headers)
    client.patch(url, json={"title": "경쟁 서비스 조사", "due_date": _days(7), "start_date": _days(2),
                            "completion_criteria": ["서비스 3개", "출처 링크"]}, headers=lead.headers)
    items = _feed(client, project, lead, task_id=task["id"], type="TASK_EDITED")
    by = {i["detail"]["key"]: i["detail"] for i in items}
    a = by["assignees"]
    assert a["from_people"] == [{"user_id": s.id, "name": "서연", "withdrawn": False}]
    assert a["to_people"] == [{"user_id": h.id, "name": "현우", "withdrawn": False}]
    assert (by["title"]["from"], by["title"]["to"]) == ("자료조사", "경쟁 서비스 조사")
    assert (by["due_date"]["from"], by["due_date"]["to"]) == (_days(5), _days(7))  # 한국 날짜
    assert (by["start_date"]["from"], by["start_date"]["to"]) == (_days(1), _days(2))
    assert by["completion_criteria"]["to"] == ["서비스 3개", "출처 링크"]
    assert all(i["actor"]["user_id"] == lead.id for i in items)


def test_body_edits_are_merged_into_versions(client, project, people, task, db, monkeypatch):
    s, lead = people["seoyeon"], people["minjun"]
    page = f"{_base(project)}/{task['id']}/page"
    client.put(page, json={"content": "서비스 A"}, headers=s.headers)
    client.put(page, json={"content": "서비스 A\n서비스 B"}, headers=s.headers)  # 10분 안 → 같은 버전
    revs = client.get(f"{page}/revisions", headers=lead.headers).json()
    assert len(revs) == 1 and revs[0]["summary"] == "2줄 추가" and revs[0]["version"] == 2

    # 10분 지나면 새 버전
    db.query(TaskPageRevision).update({TaskPageRevision.saved_at: TaskPageRevision.saved_at - timedelta(minutes=11)})
    db.commit()
    client.put(page, json={"content": "서비스 B\n서비스 C"}, headers=s.headers)
    revs = client.get(f"{page}/revisions", headers=lead.headers).json()
    assert [r["summary"] for r in revs] == ["1줄 추가, 1줄 지움", "2줄 추가"]
    one = client.get(f"{page}/revisions/{revs[0]['id']}", headers=lead.headers).json()
    assert one["content"] == "서비스 B\n서비스 C" and one["previous"] == "서비스 A\n서비스 B"
    assert one["edited_by"]["user_id"] == s.id
    assert client.get(f"{page}/revisions/999999", headers=lead.headers).json()["code"] == "REVISION_NOT_FOUND"

    items = _feed(client, project, lead, task_id=task["id"], type="BODY_EDITED")
    assert [(i["detail"]["summary"], i["detail"]["revision_id"]) for i in items] == [
        ("1줄 추가, 1줄 지움", revs[0]["id"]), ("2줄 추가", revs[1]["id"])]


def test_comment_and_file_add_edit_delete(client, project, people, task, _upload_dir):  # noqa: F811
    s, lead = people["seoyeon"], people["minjun"]
    base = f"{_base(project)}/{task['id']}"
    c = client.post(f"{base}/comments", json={"body": "출처 붙였어요"}, headers=s.headers).json()
    client.patch(f"{base}/comments/{c['id']}", json={"body": "출처 링크 붙였어요"}, headers=s.headers)
    client.delete(f"{base}/comments/{c['id']}", headers=lead.headers)  # 조장이 지움
    f = _upload(client, project, task, s, "표.pdf", make_pdf("hello"), "application/pdf").json()
    client.delete(f"{base}/files/{f['id']}", headers=s.headers)
    link = client.post(f"{base}/links", json={"url": "https://example.com", "title": "예시"}, headers=s.headers).json()
    client.delete(f"{base}/links/{link['id']}", headers=s.headers)

    items = _feed(client, project, lead, task_id=task["id"])
    got = {i["type"]: i for i in items}
    assert got["COMMENT_ADDED"]["detail"] == {"comment_id": c["id"], "preview": "", "deleted": True}  # 지운 댓글 내용은 숨김
    assert got["COMMENT_DELETED"]["actor"]["user_id"] == lead.id
    assert got["FILE_UPLOADED"]["detail"]["name"] == "표.pdf" and got["FILE_DELETED"]["detail"] == {"name": "표.pdf"}
    assert got["LINK_ADDED"]["detail"]["title"] == "예시" and got["LINK_DELETED"]["actor"]["user_id"] == s.id


def test_comment_edited_shows_new_text(client, project, people, task):
    s, lead = people["seoyeon"], people["minjun"]
    base = f"{_base(project)}/{task['id']}"
    c = client.post(f"{base}/comments", json={"body": "처음"}, headers=s.headers).json()
    client.patch(f"{base}/comments/{c['id']}", json={"body": "고친 댓글"}, headers=s.headers)
    [e] = _feed(client, project, lead, task_id=task["id"], type="COMMENT_EDITED")
    assert e["detail"] == {"comment_id": c["id"], "preview": "고친 댓글"} and e["actor"]["user_id"] == s.id


def test_related_records_latest_three_and_total(client, project, people, task):
    s = people["seoyeon"]
    for i, day in enumerate(["2026-11-01", "2026-11-03", "2026-11-05", "2026-11-07"]):
        _new(client, project, s, title=f"회의 {i}", occurred_on=day, task_ids=[task["id"]])
    _new(client, project, s, title="다른 작업 기록")
    res = client.get(f"/api/projects/{project['id']}/records", params={"task_id": task["id"], "limit": 3},
                     headers=s.headers).json()
    assert res["total"] == 4 and [r["title"] for r in res["items"]] == ["회의 3", "회의 2", "회의 1"]
    assert res["items"][0]["created_by"]["name"] == "서연" and res["items"][0]["kind"] == "MEETING"


def test_diff_summary():
    assert task_service.body_diff_summary("", "a\nb") == "2줄 추가"
    assert task_service.body_diff_summary("a", "a ") == "1줄 추가, 1줄 지움"
    assert task_service.body_diff_summary("a\n", "a") == "띄어쓰기·줄바꿈 정리"
