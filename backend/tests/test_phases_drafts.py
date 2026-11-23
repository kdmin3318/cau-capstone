"""큰 단계·계획 초안 저장·AI 작업 쪼개기 (11/16 회의, 11/17 인준)."""

import pytest

from app.services.llm_client import FakeClient
from tests.test_plan_ai import _consent, _d, _draft, ai  # noqa: F401  (ai는 fixture)
from tests.test_tasks import _base, _create


def _p(project, tail=""):
    return f"/api/projects/{project['id']}{tail}"


def test_apply_saves_phases_even_without_tasks(client, project, people):
    me = people["minjun"]
    body = {"phases": [
        {"name": "자료 조사", "description": "비슷한 서비스 보기", "tasks": [
            {"title": "서비스 3곳 조사", "start": _d(0), "due": _d(3), "owner": ""}]},
        {"name": "발표 준비", "start_date": _d(20), "end_date": _d(30), "tasks": []},  # daily의 나중 단계
    ]}
    out = client.post(_p(project, "/initial-plan"), json=body, headers=me.headers).json()
    assert out["created"] == 1 and len(out["phase_ids"]) == 2
    phases = client.get(_p(project, "/phases"), headers=me.headers).json()
    assert [(x["title"], x["task_count"], x["position"]) for x in phases] == [("자료 조사", 1, 0), ("발표 준비", 0, 1)]
    assert phases[0]["description"] == "비슷한 서비스 보기" and phases[0]["current"] is True
    assert (phases[0]["start_date"], phases[0]["end_date"]) == (_d(0), _d(3))  # 비우면 작업 기간으로
    assert (phases[1]["start_date"], phases[1]["end_date"]) == (_d(20), _d(30))
    task = client.get(f"{_base(project)}/{out['task_ids'][0]}", headers=me.headers).json()
    assert task["phase_id"] == out["phase_ids"][0]


def test_phase_crud_and_task_phase(client, project, people):
    me, s = people["minjun"], people["seoyeon"]
    a = client.post(_p(project, "/phases"), json={"title": "기획", "start_date": _d(0), "end_date": _d(7)},
                    headers=s.headers).json()
    b = client.post(_p(project, "/phases"), json={"title": "만들기", "start_date": _d(8), "end_date": _d(20)},
                    headers=s.headers).json()
    assert (a["position"], b["position"]) == (0, 1)
    bad = client.post(_p(project, "/phases"), json={"title": "x", "start_date": _d(5), "end_date": _d(1)}, headers=s.headers)
    assert bad.status_code == 422

    t = _create(client, project, me, title="화면 설계", phase_id=b["id"]).json()
    assert t["phase_id"] == b["id"]
    client.patch(f"{_base(project)}/{t['id']}", json={"phase_id": a["id"]}, headers=me.headers)
    assert client.get(_p(project, "/phases"), headers=me.headers).json()[0]["task_count"] == 1
    assert client.patch(f"{_base(project)}/{t['id']}", json={"phase_id": 999999}, headers=me.headers).status_code == 422

    assert client.patch(_p(project, f"/phases/{a['id']}"), json={"description": "아이디어 정하기"},
                        headers=s.headers).json()["description"] == "아이디어 정하기"
    client.put(_p(project, "/phases/order"), json={"ids": [b["id"], a["id"]]}, headers=s.headers)
    assert [x["title"] for x in client.get(_p(project, "/phases"), headers=s.headers).json()] == ["만들기", "기획"]
    assert client.put(_p(project, "/phases/order"), json={"ids": [b["id"]]}, headers=s.headers).status_code == 422

    # 단계를 지우면 작업은 남고 단계만 빠짐
    assert client.delete(_p(project, f"/phases/{a['id']}"), headers=s.headers).status_code == 204
    assert client.get(f"{_base(project)}/{t['id']}", headers=me.headers).json()["phase_id"] is None
    assert client.patch(_p(project, f"/phases/{a['id']}"), json={"title": "x"}, headers=s.headers).json()["code"] == "PHASE_NOT_FOUND"


def test_draft_is_saved_and_applied_once(client, project, people, ai):  # noqa: F811
    me, s = people["minjun"], people["seoyeon"]
    _consent(client, me)
    ai(FakeClient())
    first = _draft(client, project, me).json()
    assert first["draft_id"] and first["phases"][0]["description"] is not None
    # 새로고침 → 이어서 고치기
    cur = client.get(_p(project, "/plan/drafts/current"), headers=s.headers).json()
    assert cur["id"] == first["draft_id"] and cur["status"] == "OPEN" and cur["data"]["final_due"] == _d(30)
    edited = {"phases": [{"name": "기획", "tasks": [{"title": "아이디어 각자 3개", "due": _d(2), "owner": ""}]}]}
    saved = client.put(_p(project, f"/plan/drafts/{cur['id']}"), json={"data": edited, "base_version": cur["version"]},
                       headers=s.headers).json()
    assert saved["version"] == cur["version"] + 1 and saved["updated_by"]["user_id"] == s.id
    stale = client.put(_p(project, f"/plan/drafts/{cur['id']}"), json={"data": {}, "base_version": cur["version"]},
                       headers=me.headers)
    assert stale.status_code == 409 and stale.json()["code"] == "VERSION_CONFLICT"

    body = {**edited, "draft_id": cur["id"], "draft_version": saved["version"]}
    assert client.post(_p(project, "/initial-plan"), json=body, headers=me.headers).status_code == 201
    again = client.post(_p(project, "/initial-plan"), json=body, headers=s.headers)
    assert again.status_code == 409 and again.json()["code"] == "PLAN_ALREADY_APPLIED"
    assert len(client.get(f"{_base(project)}", headers=me.headers).json()) == 1  # 중복 반영 없음
    assert client.get(_p(project, "/plan/drafts/current"), headers=me.headers).json()["code"] == "PLAN_DRAFT_NOT_FOUND"

    # 새 초안을 받으면 앞 초안은 버려짐
    a = client.post(_p(project, "/plan/drafts"), json={"data": {"x": 1}}, headers=me.headers).json()
    b = client.post(_p(project, "/plan/drafts"), json={"data": {"x": 2}}, headers=me.headers).json()
    assert client.put(_p(project, f"/plan/drafts/{a['id']}"), json={"data": {}}, headers=me.headers).json()["code"] == "PLAN_DRAFT_CLOSED"
    assert client.delete(_p(project, f"/plan/drafts/{b['id']}"), headers=me.headers).status_code == 204


def test_split_phase_with_fake_ai(client, project, people, ai):  # noqa: F811
    me = people["minjun"]
    _consent(client, me)
    ai(FakeClient())
    ph = client.post(_p(project, "/phases"), json={"title": "자료 조사", "start_date": _d(0), "end_date": _d(9)},
                     headers=me.headers).json()
    _create(client, project, me, title="자료 모으기", phase_id=ph["id"])  # 이미 있는 작업은 다시 안 만듦
    out = client.post(_p(project, "/phases/split"), json={"phase_id": ph["id"], "hint": "설문은 빼 줘"},
                      headers=me.headers).json()
    titles = [t["title"] for t in out["tasks"]]
    assert titles == ["초안 쓰기", "함께 점검하기"] and out["dropped"] == 1
    assert all(_d(0) <= t["start_date"] <= t["due_date"] <= _d(9) for t in out["tasks"])
    assert out["phase"]["id"] == ph["id"] and out["tasks"][0]["criteria"]
    # 아직 초안인 단계 (이름·기간만)
    draft_phase = client.post(_p(project, "/phases/split"), json={"title": "발표 준비", "start_date": _d(10), "end_date": _d(16)},
                              headers=me.headers).json()
    assert len(draft_phase["tasks"]) == 3 and draft_phase["phase"]["id"] is None
    assert client.post(_p(project, "/phases/split"), json={"title": "x"}, headers=me.headers).json()["code"] == "PHASE_REQUIRED"


@pytest.mark.parametrize("who", ["seoyeon"])
def test_split_needs_consent(client, project, people, ai, who):  # noqa: F811
    ai(FakeClient())
    res = client.post(_p(project, "/phases/split"), json={"title": "x", "start_date": _d(0), "end_date": _d(3)},
                      headers=people[who].headers)
    assert res.status_code == 403 and res.json()["code"] == "PLAN_CONSENT_REQUIRED"
