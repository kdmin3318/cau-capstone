"""AI 팀원에게 맡기기: 보고서 취합본·PPT 발표 초안 (11/17 동민)."""

import io

import pytest
from docx import Document
from pptx import Presentation

from app.services import ai_deliverable
from app.services.judgment import run_judgment_cycle
from app.services.llm_client import FakeClient, LlmReply
from tests.test_files import (  # noqa: F401  (_upload_dir는 fixture)
    _upload,
    _upload_dir,
    make_pdf,
)
from tests.test_plan_ai import _consent, _d
from tests.test_tasks import _base, _create


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(ai_deliverable, "get_client", lambda: fake)
        return fake
    return _use


class Rec(FakeClient):
    def __init__(self):
        self.prompts = []

    def chat_json(self, system, user, *, schema):
        self.prompts.append((system, user))
        return super().chat_json(system, user, schema=schema)


@pytest.fixture
def work(client, project, people):
    lead, s = people["minjun"], people["seoyeon"]
    a = _create(client, project, lead, title="경쟁 서비스 조사", assignee_ids=[s.id]).json()
    b = _create(client, project, lead, title="설문 결과 정리", assignee_ids=[people["hyunwoo"].id]).json()
    client.put(f"{_base(project)}/{a['id']}/page", json={"content": "노션·잔디·플로우를 비교했어요. 연락처 010-1234-5678"},
               headers=s.headers)
    return a, b


def _ai_task(client, project, who, sources, formats=("보고서", "PPT")):
    return client.post(_base(project), json={
        "title": "중간 발표 자료", "due_date": _d(5), "assignee_ids": [],
        "ai_assignment": {"formats": list(formats), "instructions": "발표 10분 분량", "sources": sources}},
        headers=who.headers)


def test_create_ai_task_rules(client, project, people, work):
    lead, s = people["minjun"], people["seoyeon"]
    a, b = work
    res = _ai_task(client, project, lead, [{"kind": "TASK", "id": a["id"]}, {"kind": "TASK", "id": b["id"]}])
    assert res.status_code == 201, res.text
    t = res.json()
    assert t["assignees"] == [] and t["ai_assignment"]["formats"] == ["보고서", "PPT"]
    src = t["ai_assignment"]["sources"]
    assert [x["title"] for x in src] == ["경쟁 서비스 조사", "설문 결과 정리"] and src[0]["owner"] == "서연"
    assert src[0]["confirmed"] is False

    # 사람과 같이 못 고름, 다른 작업·없는 파일 못 고름, 자료 없으면 안 됨
    bad = client.post(_base(project), json={"title": "x", "due_date": _d(3), "assignee_ids": [s.id],
                                            "ai_assignment": {"formats": ["PPT"], "sources": [{"kind": "TASK", "id": a["id"]}]}},
                      headers=lead.headers)
    assert bad.status_code == 422
    assert _ai_task(client, project, lead, [{"kind": "TASK", "id": 999999}]).status_code == 422
    assert _ai_task(client, project, lead, [{"kind": "FILE", "id": 999999}]).status_code == 422
    assert _ai_task(client, project, lead, []).status_code == 422
    assert _ai_task(client, project, lead, [{"kind": "TASK", "id": t["id"]}]).status_code == 422  # AI 작업은 자료로 못 고름
    # 사람 담당자 작업은 여전히 1명 이상
    assert client.post(_base(project), json={"title": "x", "due_date": _d(3), "assignee_ids": []},
                       headers=lead.headers).status_code == 422
    assert client.patch(f"{_base(project)}/{t['id']}", json={"assignee_ids": [s.id]}, headers=lead.headers).status_code == 422
    assert client.patch(f"{_base(project)}/{a['id']}", json={"assignee_ids": []}, headers=lead.headers).status_code == 422
    # 자료 바꾸기
    upd = client.patch(f"{_base(project)}/{t['id']}", json={"ai_assignment": {
        "formats": ["PPT"], "sources": [{"kind": "TASK", "id": b["id"]}]}}, headers=lead.headers).json()
    assert upd["ai_assignment"]["formats"] == ["PPT"] and len(upd["ai_assignment"]["sources"]) == 1


def test_generate_both_formats_and_download(client, project, people, work, ai, _upload_dir):  # noqa: F811
    lead, s, h = people["minjun"], people["seoyeon"], people["hyunwoo"]
    _consent(client, lead, s)  # 현우는 동의 안 함 → 현우 작업은 빠짐
    a, b = work
    f = _upload(client, project, a, s, "인터뷰.pdf", make_pdf("interview notes"), "application/pdf").json()
    t = _ai_task(client, project, lead, [{"kind": "TASK", "id": a["id"]}, {"kind": "TASK", "id": b["id"]},
                                         {"kind": "FILE", "id": f["id"]}]).json()
    fake = ai(Rec())
    out = client.post(f"{_base(project)}/{t['id']}/ai-deliverable", json={}, headers=s.headers).json()
    _system, prompt = fake.prompts[0]
    assert "[S1] 작업: 경쟁 서비스 조사" in prompt and "[S3] 파일: 인터뷰.pdf" in prompt
    assert "설문 결과 정리" not in prompt and "서연" not in prompt and "010-1234-5678" not in prompt  # 동의·이름·전화 가림
    assert "발표 10분 분량" in prompt and len(fake.prompts) == 2
    assert out["status"] == "DRAFTING" and [d["format"] for d in out["latest"]] == ["보고서", "PPT"]
    report, ppt = out["latest"]
    assert report["skipped"] == [{"kind": "TASK", "id": b["id"], "title": "설문 결과 정리", "reason": "NO_CONSENT"}]
    assert report["content"]["sections"][0]["sources"] == ["S1"] and report["sources"][0]["title"] == "경쟁 서비스 조사"
    assert ppt["content"]["slides"][0]["note"]

    doc = client.get(f"/api{report['download_path']}", headers=lead.headers)
    assert doc.status_code == 200 and doc.headers["content-type"].endswith("wordprocessingml.document")
    text = "\n".join(p.text for p in Document(io.BytesIO(doc.content)).paragraphs)
    assert "가짜 AI 보고서" in text and "출처: 경쟁 서비스 조사" in text
    deck = client.get(f"/api{ppt['download_path']}", headers=lead.headers)
    prs = Presentation(io.BytesIO(deck.content))
    assert len(prs.slides) == 1 + 2 and "출처: 경쟁 서비스 조사" in prs.slides[1].notes_slide.notes_text_frame.text

    # 다시 만들면 v2, PPT만
    again = client.post(f"{_base(project)}/{t['id']}/ai-deliverable", json={"formats": ["PPT"]}, headers=s.headers).json()
    assert {d["format"]: d["version"] for d in again["latest"]} == {"보고서": 1, "PPT": 2} and again["attempts"] == 3

    # 완료: 조장·맡긴 사람만
    assert client.post(f"{_base(project)}/{t['id']}/ai-deliverable/accept", headers=h.headers).status_code == 403
    done = client.post(f"{_base(project)}/{t['id']}/ai-deliverable/accept", headers=lead.headers).json()
    assert done["status"] == "COMPLETED"


def test_ai_task_is_left_out_of_deadline_and_alerts(client, project, people, work, db):
    from datetime import timedelta

    from app.core.time import now_utc
    from app.models import Task

    lead = people["minjun"]
    a, _ = work
    t = _ai_task(client, project, lead, [{"kind": "TASK", "id": a["id"]}]).json()
    task = db.get(Task, t["id"])
    task.due_at = now_utc() - timedelta(hours=1)
    db.commit()
    run_judgment_cycle(now_utc())
    assert client.get(f"{_base(project)}/{t['id']}", headers=lead.headers).json()["status"] == "NOT_STARTED"  # 미제출 안 됨
    attention = client.get(f"/api/projects/{project['id']}/attention", headers=lead.headers).json()
    assert all((x.get("task") or {}).get("id") != t["id"] for x in attention)  # '담당자 없음' 목록에 안 뜸


def test_errors(client, project, people, work, ai):
    lead, s = people["minjun"], people["seoyeon"]
    a, b = work
    t = _ai_task(client, project, lead, [{"kind": "TASK", "id": b["id"]}]).json()
    url = f"{_base(project)}/{t['id']}/ai-deliverable"
    assert client.post(url, json={}, headers=s.headers).json()["code"] == "AI_CONSENT_REQUIRED"
    _consent(client, s)
    ai(Rec())
    assert client.post(url, json={}, headers=s.headers).json()["code"] == "AI_NO_SOURCES"  # 현우 미동의 작업뿐
    assert client.post(f"{_base(project)}/{a['id']}/ai-deliverable", json={}, headers=s.headers).json()["code"] == "NOT_AI_TASK"
    assert client.post(f"{url}/accept", headers=lead.headers).json()["code"] == "AI_NOT_MADE"

    class Bad:
        model = "x"

        def chat_json(self, system, user, *, schema):
            return LlmReply({"title": "빈 것"}, "x")

    _consent(client, people["hyunwoo"])
    ai(Bad())
    res = client.post(url, json={}, headers=s.headers)
    assert res.status_code == 502 and res.json()["code"] == "AI_FAILED"
    assert client.get(url, headers=s.headers).json()["attempts"] == 2 and client.get(url, headers=s.headers).json()["latest"] == []


def test_ai_metrics_from_real_records(client, project, people, work, ai, db):
    """evals/metrics.md의 운영 지표가 실제 기록에서 계산되는지."""
    from app.scripts.ai_metrics import collect

    lead, s = people["minjun"], people["seoyeon"]
    _consent(client, lead, s)
    a, _ = work
    t = _ai_task(client, project, lead, [{"kind": "TASK", "id": a["id"]}], formats=("보고서",)).json()
    ai(Rec())
    client.post(f"{_base(project)}/{t['id']}/ai-deliverable", json={}, headers=s.headers)
    client.post(f"{_base(project)}/{t['id']}/ai-deliverable", json={}, headers=s.headers)
    client.post(f"{_base(project)}/{t['id']}/ai-deliverable/accept", headers=lead.headers)
    client.post(f"/api/projects/{project['id']}/plan/drafts", json={"data": {"x": 1}}, headers=lead.headers)

    m = collect(db)
    d = m["8. AI 팀원 결과물"]
    assert d["만든 결과물"] == 2 and d["출처 단 비율 (절·슬라이드)"] == 1 and d["자료 반영률 (고른 자료 중 출처로 쓰인 것)"] == 1
    assert d["완료율 (만든 작업 중 [완료])"] == 1 and d["완료까지 평균 버전"] == 2
    assert m["3. 첫 계획 초안"]["초안 수"] == 1 and m["3. 첫 계획 초안"]["초안 반영률 (반영 / 반영+버림)"] is None
    assert m["1. 완료 조건 판정"]["판정 항목 수"] == 0
