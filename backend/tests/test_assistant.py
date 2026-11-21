"""AI 팀원에게 물어보기: 출처·인용 확인·작업 카드·이름 바꾸기·동의·횟수 제한."""

from datetime import timedelta

import pytest

from app.core.time import today_kst
from app.services import assistant
from app.services.llm_client import LlmError, LlmReply
from tests.test_tasks import _base, _create


class Recorder:
    """보낸 프롬프트를 기록하고 정해 둔 답을 돌려주는 가짜 AI."""

    model = "test-model"

    def __init__(self, reply=None, error=None):
        self.reply = reply or {}
        self.error = error
        self.prompts: list[str] = []

    def chat_json(self, system, user, *, schema):
        self.prompts.append(user)
        if self.error:
            raise LlmError(self.error)
        data = self.reply(user) if callable(self.reply) else self.reply
        return LlmReply({"answer": "", "quote": "", "quote_source": "", "sources": [], "task_ids": [], **data}, self.model)


@pytest.fixture
def ai(monkeypatch, settings):
    def _use(fake):
        monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
        monkeypatch.setattr(assistant, "get_client", lambda: fake)
        return fake

    return _use


def _consent(client, *people_):
    for p in people_:
        client.put("/api/users/me/llm-consent", json={"agree": True}, headers=p.headers)


def _url(project, tail=""):
    return f"/api/projects/{project['id']}/assistant{tail}"


def _ask(client, project, who, q):
    return client.post(_url(project, "/ask"), json={"question": q}, headers=who.headers)


@pytest.fixture
def team_data(client, project, people):
    """시안처럼: 경쟁 브랜드 자료조사(서연·현우) + 서연 댓글 '가격대는 공식 홈페이지 기준으로 맞추자'."""
    s, h, lead = people["seoyeon"], people["hyunwoo"], people["minjun"]
    today = today_kst()
    research = _create(client, project, lead, title="경쟁 브랜드 자료조사", assignee_ids=[s.id, h.id],
                       start_date=today.isoformat(), due_date=(today + timedelta(days=3)).isoformat()).json()
    slides = _create(client, project, lead, title="발표 자료 초안", assignee_ids=[lead.id],
                     start_date=today.isoformat(), due_date=(today + timedelta(days=5)).isoformat()).json()
    client.post(f"{_base(project)}/{research['id']}/comments", json={"body": "가격대는 공식 홈페이지 기준으로 맞추자"}, headers=s.headers)
    client.put(f"{_base(project)}/{research['id']}/page", json={"content": "브랜드 A: 2~5만 원, 대학생\n연락처 010-1234-5678"}, headers=s.headers)
    return {"research": research, "slides": slides}


def test_answer_with_verified_quote_and_comment_source(client, project, people, team_data, ai, db):
    _consent(client, people["seoyeon"], people["hyunwoo"], people["minjun"])
    cid = db.execute(__import__("sqlalchemy").text("SELECT id FROM task_comments")).scalar()
    fake = ai(Recorder({"answer": "공식 홈페이지 가격을 기준으로 맞추기로 했어요.",
                        "quote": "가격대는 공식 홈페이지 기준으로 맞추자", "quote_source": f"C{cid}", "sources": [f"C{cid}"]}))
    res = _ask(client, project, people["minjun"], "경쟁 브랜드 가격대는 무슨 기준으로 적기로 했지?")
    assert res.status_code == 200, res.text
    a = res.json()["answer"]
    assert a["answer"] == "공식 홈페이지 가격을 기준으로 맞추기로 했어요."
    assert a["quote"]["text"] == "가격대는 공식 홈페이지 기준으로 맞추자"
    src = a["sources"][0]
    assert src["type"] == "COMMENT" and src["author"]["name"] == "서연" and src["label"].startswith("경쟁 브랜드 자료조사 · 서연 댓글 ")

    # 보낸 글: 이름은 팀원N, 전화번호는 가림, 출처 번호가 붙음
    sent = fake.prompts[0]
    assert "서연" not in sent and "현우" not in sent and "민준" not in sent and "팀원" in sent
    assert "010-1234-5678" not in sent and f"[C{cid}]" in sent and f"[T{team_data['research']['id']}]" in sent


def test_made_up_quote_is_dropped(client, project, people, team_data, ai):
    _consent(client, people["seoyeon"], people["hyunwoo"], people["minjun"])
    tid = team_data["research"]["id"]
    ai(Recorder({"answer": "쿠팡 가격 기준이에요.", "quote": "쿠팡 기준으로 하자", "quote_source": f"T{tid}", "sources": [f"T{tid}"]}))
    a = _ask(client, project, people["minjun"], "가격 기준?").json()["answer"]
    assert a["quote"] is None  # 원문에 없는 인용은 안 보여 줌
    assert a["sources"] == [{"type": "TASK", "label": "경쟁 브랜드 자료조사", "task_id": tid, "task_title": "경쟁 브랜드 자료조사", "author": None, "at": None}]


def test_task_cards_come_from_db_not_ai(client, project, people, team_data, ai):
    _consent(client, people["minjun"])
    r, sl = team_data["research"], team_data["slides"]
    ai(Recorder({"answer": "다음 주 마감인 작업은 2개예요.", "sources": ["CALENDAR"], "task_ids": [r["id"], sl["id"], 999999]}))
    a = _ask(client, project, people["minjun"], "다음 주 마감인 작업 뭐 있어?").json()["answer"]
    assert [t["title"] for t in a["tasks"]] == ["경쟁 브랜드 자료조사", "발표 자료 초안"]  # 없는 작업 번호는 버림
    assert [p["name"] for p in a["tasks"][0]["assignees"]] == ["서연", "현우"]
    assert a["sources"] == [{"type": "CALENDAR", "label": "팀 달력", "task_id": None, "task_title": None, "author": None, "at": None}]


def test_names_restored_in_answer(client, project, people, team_data, ai):
    _consent(client, people["minjun"])

    def reply(user):
        # 프롬프트에서 서연에게 붙은 번호를 찾아 그 번호로 답함
        alias = next(line for line in user.splitlines() if line.startswith("팀원:"))
        return {"answer": f"{alias.split(', ')[1].split(' ')[0]}님이 맡고 있어요."}

    ai(Recorder(reply))
    a = _ask(client, project, people["minjun"], "누가 맡았어?").json()["answer"]
    assert a["answer"] == "서연님이 맡고 있어요."


def test_unconsented_people_text_is_not_sent(client, project, people, team_data, ai):
    _consent(client, people["minjun"])  # 서연·현우는 동의 안 함
    fake = ai(Recorder({"answer": "몰라요"}))
    _ask(client, project, people["minjun"], "가격 기준?")
    sent = fake.prompts[0]
    assert "공식 홈페이지" not in sent and "브랜드 A" not in sent
    assert sent.count(assistant.PRIVATE) == 2  # 댓글 1 + 본문 1
    assert "경쟁 브랜드 자료조사" in sent  # 작업 이름·일정은 보냄


def test_no_ai_feedback_is_sent(client, project, people, team_data, ai, db):
    from sqlalchemy import text

    _consent(client, people["minjun"])
    fake = ai(Recorder({"answer": "x"}))
    _ask(client, project, people["minjun"], "피드백 알려줘")
    assert "feedback" not in fake.prompts[0].lower() and "보완" not in fake.prompts[0]
    assert db.execute(text("SELECT count(*) FROM llm_evaluations")).scalar() == 0


def test_requires_consent_and_limits(client, project, people, team_data, ai, settings, monkeypatch, db):
    ai(Recorder({"answer": "네"}))
    me = people["minjun"]
    res = _ask(client, project, me, "안녕")
    assert res.status_code == 403 and res.json()["code"] == "ASSISTANT_CONSENT_REQUIRED"
    ov = client.get(_url(project), headers=me.headers).json()
    assert ov["available"] is False and ov["unavailable_code"] == "CONSENT_REQUIRED"

    _consent(client, me)
    # 11/20 동민: 횟수 대신 팀 공용 하루 토큰
    from tests.test_ai_budget import spend

    monkeypatch.setattr(settings, "AI_TEAM_DAILY_TOKENS", 10_000)
    assert _ask(client, project, me, "하나").status_code == 200
    ov = client.get(_url(project), headers=me.headers).json()
    assert ov["ai_usage"]["limit_tokens"] == 10_000 and ov["available"] is True
    spend(db, project["id"], 10_000, "OUTPUT")  # 다른 기능에서 다 씀
    res = _ask(client, project, me, "둘")
    assert res.status_code == 429 and res.json()["code"] == "ASSISTANT_DAILY_LIMIT" and "사용량" in res.json()["message"]
    ov = client.get(_url(project), headers=me.headers).json()
    assert ov["available"] is False and ov["ai_usage"]["percent"] == 100
    # 팀이 같이 씀
    _consent(client, people["seoyeon"])
    assert _ask(client, project, people["seoyeon"], "하나").status_code == 429


def test_ai_failure_does_not_use_up_count(client, project, people, team_data, ai, settings, monkeypatch):
    me = people["minjun"]
    _consent(client, me)
    ai(Recorder(error="Gemini 호출 실패: HTTP 503"))
    res = _ask(client, project, me, "질문")
    assert res.status_code == 502 and res.json()["code"] == "ASSISTANT_FAILED"
    ai(Recorder({"answer": "됐어요"}))
    assert _ask(client, project, me, "질문").status_code == 200


def test_off_and_members_only(client, project, people, settings, monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "off")
    _consent(client, people["minjun"])
    assert _ask(client, project, people["minjun"], "안녕").json()["code"] == "ASSISTANT_AI_OFF"
    assert _ask(client, project, people["outsider"], "안녕").status_code == 403
    assert client.post(_url(project, "/ask"), json={"question": "  "}, headers=people["minjun"].headers).status_code == 422


def test_history_and_followup_context(client, project, people, team_data, ai):
    me = people["minjun"]
    _consent(client, me)
    fake = ai(Recorder({"answer": "공식 홈페이지 기준이에요."}))
    _ask(client, project, me, "가격 기준?")
    _ask(client, project, me, "그럼 출처는?")
    assert "<previous>" in fake.prompts[1] and "가격 기준?" in fake.prompts[1]
    hist = client.get(_url(project, "/messages"), headers=me.headers).json()
    assert [m["question"] for m in hist] == ["가격 기준?", "그럼 출처는?"]
    assert client.get(_url(project, "/messages"), headers=people["seoyeon"].headers).json() == []  # 내 것만


def test_previous_turns_are_redacted_too(client, project, people, team_data, ai):
    """동민 #23 리뷰: 첫 질문의 이메일은 가려졌는데, 다음 질문의 <previous>로는 그대로 나가던 것."""
    me = people["minjun"]
    _consent(client, me)
    fake = ai(Recorder({"answer": "kim@test.com 으로 보낸 자료는 없어요. 010-1234-5678도요."}))
    _ask(client, project, me, "kim@test.com 이 메일로 자료 보낸 거 정리돼 있어?")
    _ask(client, project, me, "그럼 출처는?")
    for prompt in fake.prompts:
        assert "kim@test.com" not in prompt and "010-1234-5678" not in prompt
    assert "<previous>" in fake.prompts[1] and "[이메일]" in fake.prompts[1]
    # 화면에 보이는 내 질문 기록은 원래대로
    assert client.get(_url(project, "/messages"), headers=me.headers).json()[0]["question"].startswith("kim@test.com")


def test_overview_and_suggestions(client, project, people, team_data, ai):
    ai(Recorder({}))
    _consent(client, people["minjun"])
    ov = client.get(_url(project), headers=people["minjun"].headers).json()
    assert ov["available"] is True and ov["task_count"] == 2
    assert ov["subtitle"] == "팀 작업 2개와 댓글·일정·AI 팀원 기억을 보고 답해요"
    assert ov["suggestions"][0] == "경쟁 브랜드 자료조사 어디까지 됐어?"  # 내 작업이 아닌 진행 중 작업
    assert "다음 주 마감인 작업 뭐 있어?" in ov["suggestions"]


def test_fake_client_end_to_end(client, project, people, team_data, settings, monkeypatch):
    """키 없이 화면 붙일 때 쓰는 가짜 AI로도 출처·인용까지 돌아감."""
    monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
    _consent(client, people["seoyeon"], people["hyunwoo"], people["minjun"])
    a = _ask(client, project, people["minjun"], "가격대 기준 뭐였지?").json()["answer"]
    assert a["quote"]["text"] == "가격대는 공식 홈페이지 기준으로 맞추자" and a["sources"][0]["type"] == "COMMENT"
    a = _ask(client, project, people["minjun"], "다음 주 마감 작업?").json()["answer"]
    assert len(a["tasks"]) == 2


def test_advice_is_separate_from_answer(client, project, people, team_data, ai):
    """11/21 동민: 기록만 보고 답하다 보니 조언을 못 함 → 조언은 advice 칸에 따로 (팀 사실과 섞지 않게)."""
    me = people["minjun"]
    _consent(client, me)

    def reply(user):
        alias = next(line for line in user.splitlines() if line.startswith("팀원:")).split(", ")[1].split(" ")[0]
        return {"answer": "팀 기록에는 아직 없어요.", "advice": f"1. {alias}와 순서를 정해 보세요. 2. 리허설을 한 번 해 보세요. [T3]"}

    ai(Recorder(reply))
    a = _ask(client, project, me, "발표 준비 어떻게 하면 좋을까?").json()["answer"]
    assert a["answer"] == "팀 기록에는 아직 없어요."
    assert a["advice"] == "1. 서연와 순서를 정해 보세요. 2. 리허설을 한 번 해 보세요."  # 이름 되돌리고 기록 번호 뺌
    ai(Recorder({"answer": "11/27이에요."}))
    assert _ask(client, project, me, "중간 발표 언제야?").json()["answer"]["advice"] == ""
    assert "advice" in assistant.SYSTEM_PROMPT and assistant.PROMPT_VERSION == "v4"
