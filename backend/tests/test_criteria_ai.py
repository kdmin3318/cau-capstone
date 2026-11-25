"""완료 조건 'AI 팀원에게 받기': 추천·점검·동의·횟수·실패, 비워 둔 조건 자동 채우기 + 알림."""


import pytest
from sqlalchemy import select

from app.core.time import now_utc
from app.models import AssistantMessage, Task
from app.services import criteria_ai
from app.services.llm_client import FakeClient, LlmError, LlmReply
from tests.test_tasks import _create


class Recorder:
    model = "test-model"

    def __init__(self, reply=None, error=None):
        self.reply = reply or {}
        self.error = error
        self.prompts: list[str] = []

    def chat_json(self, system, user, *, schema):
        self.prompts.append(user)
        if self.error:
            raise LlmError(self.error)
        return LlmReply({"suggestions": [], "reviews": [], "note": "", **self.reply}, self.model)


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(criteria_ai, "get_client", lambda: fake)
        return fake

    return _use


def _consent(client, *people_):
    for p in people_:
        client.put("/api/users/me/llm-consent", json={"agree": True}, headers=p.headers)


def _assist(client, project, who, **body):
    return client.post(f"/api/projects/{project['id']}/criteria/assist", json=body, headers=who.headers)


def test_suggest_when_empty(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    fake = ai(Recorder({"suggestions": ["설문 문항 10개 이상", "설문 문항 10개 이상", "  응답 30명 이상  ", ""],
                        "note": "응답 30명은 비슷한 수업 설문 기준이에요."}))
    res = _assist(client, project, me, title="설문 조사 진행", description="학식 만족도")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "suggest"
    assert body["suggestions"] == ["설문 문항 10개 이상", "응답 30명 이상"]  # 중복·빈 줄 정리
    assert body["reviews"] == [] and body["note"].startswith("응답 30명")
    assert body["remaining_today"] > 0 and body["ai_usage"]["used_tokens"] == 0
    assert "설문 조사 진행" in fake.prompts[0] and "학식 만족도" in fake.prompts[0]


def test_review_vague_line_gets_rewrite(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder({"reviews": [
        {"index": 0, "checkable": True, "reason": "", "rewrite": []},
        {"index": 1, "checkable": False, "reason": "무엇을 보면 '꼼꼼하다'인지 정해져 있지 않아요.",
         "rewrite": ["경쟁 브랜드 3곳 이상", "브랜드마다 가격대·주 고객층 적기"]},
        {"index": 9, "checkable": False, "reason": "없는 줄", "rewrite": ["x"]},
    ]}))
    res = _assist(client, project, me, title="경쟁 브랜드 자료조사", criteria=["출처 링크 첨부", "꼼꼼하게 조사하기"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "review" and body["suggestions"] == []
    assert [r["index"] for r in body["reviews"]] == [1]  # 없는 줄은 버림, 확인할 수 있는 줄은 안 돌려줌 (11/21)
    assert body["ok_count"] == 1
    vague = body["reviews"][0]
    assert vague["text"] == "꼼꼼하게 조사하기" and vague["checkable"] is False
    assert vague["rewrite"] == ["경쟁 브랜드 3곳 이상", "브랜드마다 가격대·주 고객층 적기"]
    assert all(r["checked"] for r in body["reviews"])


def test_review_lines_ai_skipped_are_not_shown_as_ok(client, project, people, ai):
    """인준 #28 리뷰: AI가 빠뜨린 줄이 '확인 가능'으로 보이면 안 됨. 바꿀 문장이 없어도 '어렵다'는 유지."""
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder({"reviews": [
        {"index": 0, "checkable": False, "reason": "", "rewrite": []},
        {"index": 2, "checkable": True, "reason": "", "rewrite": []},
    ]}))
    body = _assist(client, project, me, title="자료조사", criteria=["열심히", "출처 3개", "요약 1쪽"]).json()
    a, b = body["reviews"]  # 확인할 수 있는 3번째 줄은 빠짐 (11/21 동민: '그대로 두기' 안 띄우기)
    assert (a["checked"], a["checkable"], a["rewrite"]) == (True, False, []) and a["reason"]
    assert (b["checked"], b["checkable"]) == (False, False) and "점검하지 못했어요" in b["reason"]
    assert body["ok_count"] == 1


def test_other_tasks_in_prompt_but_not_self(client, project, people, ai):
    lead = people["minjun"]
    _consent(client, lead)
    t = _create(client, project, lead, title="발표 자료 초안").json()
    _create(client, project, lead, title="설문지 만들기")
    fake = ai(Recorder({"suggestions": ["슬라이드 10장 이상"]}))
    assert _assist(client, project, lead, title="발표 자료 초안", task_id=t["id"]).status_code == 200
    prompt = fake.prompts[0]
    assert "설문지 만들기" in prompt
    assert prompt.count("발표 자료 초안") == 1  # 자기 자신은 '다른 작업'에 없음


def test_consent_required_and_ai_off(client, project, people, ai, monkeypatch):
    me = people["minjun"]
    ai(Recorder({"suggestions": ["a"]}))
    res = _assist(client, project, me, title="자료조사")
    assert res.status_code == 403 and res.json()["code"] == "CRITERIA_CONSENT_REQUIRED"
    _consent(client, me)
    monkeypatch.setattr(criteria_ai, "get_client", lambda: None)
    res = _assist(client, project, me, title="자료조사")
    assert res.status_code == 503 and res.json()["code"] == "CRITERIA_AI_OFF"


def test_daily_limit_shared_with_team(client, project, people, ai, monkeypatch, settings, db):
    """11/20 동민: 기능별 횟수 대신 팀 공용 하루 토큰. 질문에서 다 쓰면 조건 추천도 못 받음."""
    from tests.test_ai_budget import spend

    me = people["minjun"]
    _consent(client, me)
    ai(Recorder({"suggestions": ["a"]}))
    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 5_000)
    assert _assist(client, project, me, title="자료조사").status_code == 200
    spend(db, project["id"], 5_000, "ASK")
    res = _assist(client, project, me, title="자료조사")
    assert res.status_code == 429 and res.json()["code"] == "CRITERIA_DAILY_LIMIT"
    hist = client.get(f"/api/projects/{project['id']}/assistant/messages", headers=me.headers).json()
    assert hist == []  # 질문 기록에 조건 받기는 안 섞임


def test_failure_does_not_use_count(client, project, people, ai, db):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder(error="timeout"))
    res = _assist(client, project, me, title="자료조사")
    assert res.status_code == 502 and res.json()["code"] == "CRITERIA_AI_FAILED"
    ai(Recorder({"suggestions": ["a"]}))
    assert _assist(client, project, me, title="자료조사").status_code == 200
    kinds = db.scalars(select(AssistantMessage.status).where(AssistantMessage.kind == "CRITERIA").order_by(AssistantMessage.id)).all()
    assert kinds == ["FAILED", "DONE"]


def test_bad_input(client, project, people, ai):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder({"suggestions": ["a"]}))
    assert _assist(client, project, me, title="   ").status_code == 422
    assert _assist(client, project, me, title="x", criteria=["a"] * 21).status_code == 422
    other = client.post("/api/projects", json={"name": "다른 팀"}, headers=people["outsider"].headers).json()
    foreign = _create(client, other, people["outsider"], title="남의 작업").json()
    res = _assist(client, project, me, title="x", task_id=foreign["id"])
    assert res.status_code == 404 and res.json()["code"] == "TASK_NOT_FOUND"
    assert _assist(client, project, people["outsider"], title="x").status_code == 403


def test_fake_provider_gives_usable_answer(client, project, people, monkeypatch, settings):
    """LLM_PROVIDER=fake 로 화면을 만들 때 쓰는 답 (키 없이)."""
    me = people["minjun"]
    _consent(client, me)
    monkeypatch.setattr(criteria_ai, "get_client", lambda: FakeClient())
    s = _assist(client, project, me, title="설문 조사 진행").json()
    assert s["mode"] == "suggest" and 3 <= len(s["suggestions"]) <= 5
    r = _assist(client, project, me, title="자료조사", criteria=["열심히 하기", "출처 3개 이상"]).json()
    assert [x["checkable"] for x in r["reviews"]] == [False] and r["ok_count"] == 1
    assert r["reviews"][0]["rewrite"]


def test_empty_criteria_are_not_filled_on_the_cycle(client, project, people, ai, db):
    """11/15 회의: 1분 주기 자동 채우기는 뺌 (호출이 계속 늘어서). 사람이 '받기'를 누를 때만 AI를 부름."""
    from app.services.judgment import run_judgment_cycle

    lead = people["minjun"]
    _consent(client, lead)
    fake = ai(Recorder({"suggestions": ["a 1개"]}))
    t = _create(client, project, lead, title="조건 없는 작업").json()
    run_judgment_cycle(now_utc())
    db.expire_all()
    assert db.get(Task, t["id"]).completion_criteria == []
    assert fake.prompts == []



def test_shared_criteria_rules_in_every_prompt():
    """11/21 동민: 완료 조건을 만드는 네 곳이 같은 규칙을 씀 (판정 기준이 흔들리지 않게)."""
    from app.services import plan_ai, plan_revise
    from app.services.criteria_rules import CRITERIA_RULES

    for prompt in (criteria_ai.SYSTEM_PROMPT, plan_ai.SYSTEM_PROMPT, plan_ai.SPLIT_PROMPT, plan_revise.SYSTEM_PROMPT):
        assert CRITERIA_RULES in prompt
    assert "팀원 의견과 반영 여부 정리" in CRITERIA_RULES  # '결과물 밖에서만' 오판 사례
