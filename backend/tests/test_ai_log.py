"""AI 호출 기록 (11/16 회의): 기능마다 속도·실패·토큰·비용이 같은 모양으로 ai_calls에 쌓이는지."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.models.ai_call import AiCall
from app.scripts.ai_usage import failures, summarize
from app.services import ai_log, assistant, llm_client
from app.services.llm_client import GeminiClient, LlmError, LlmReply, Usage
from tests.test_assistant import Recorder, _ask, _consent
from tests.test_llm_client import gemini_settings, ok_body


class Fake:
    model = "fake-model"

    def __init__(self, usage=None, error=None):
        self.usage, self.error = usage, error

    def chat_json(self, system, user, *, schema):
        if self.error:
            raise self.error
        return LlmReply({"ok": True}, self.model, self.usage, attempts=1)


@pytest.fixture
def clock(monkeypatch):
    t = iter([100.0, 101.25] * 10)
    monkeypatch.setattr(ai_log, "_clock", lambda: next(t))


def _rows(db) -> list[AiCall]:
    db.expire_all()
    return list(db.scalars(select(AiCall).order_by(AiCall.id)))


def test_success_row_with_tokens_time_and_cost(db, settings, monkeypatch, clock):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "LLM_PRICE_INPUT_PER_MTOK", 0.10)
    monkeypatch.setattr(settings, "LLM_PRICE_OUTPUT_PER_MTOK", 0.40)
    c = ai_log.logged(Fake(Usage(1000, 200, 50)), feature="ASK", prompt_version="v1", team_id=7, user_id=3)
    assert c.chat_json("s", "u", schema={}).data == {"ok": True}

    [r] = _rows(db)
    assert (r.feature, r.team_id, r.user_id, r.status, r.provider, r.model) == ("ASK", 7, 3, "OK", "gemini", "fake-model")
    assert (r.input_tokens, r.output_tokens, r.thinking_tokens, r.duration_ms, r.attempts) == (1000, 200, 50, 1250, 1)
    # 1000×0.10/100만 + (200+50)×0.40/100만 = 0.0001 + 0.0001  ('생각' 토큰은 출력 단가)
    assert r.cost_usd == Decimal("0.000200")


def test_no_price_means_cost_left_empty_but_tokens_kept(db, clock, settings, monkeypatch):
    # .env에 LLM_PRICE_*를 넣어도 이 테스트는 '단가 없음'을 봐야 함 (11/23 동민 리뷰)
    monkeypatch.setattr(settings, "LLM_PRICE_INPUT_PER_MTOK", 0.0)
    monkeypatch.setattr(settings, "LLM_PRICE_OUTPUT_PER_MTOK", 0.0)
    ai_log.logged(Fake(Usage(10, 5)), feature="PLAN", prompt_version="v1").chat_json("s", "u", schema={})
    [r] = _rows(db)
    assert r.cost_usd is None and r.input_tokens == 10 and r.team_id is None


def test_failure_is_recorded_with_kind_and_raised_again(db, clock):
    err = LlmError("Gemini 호출 실패: HTTP 503", attempts=2)
    c = ai_log.logged(Fake(error=err), feature="MEMORY", prompt_version="v1", team_id=1)
    with pytest.raises(LlmError):
        c.chat_json("s", "u", schema={})
    [r] = _rows(db)
    assert (r.status, r.error_kind, r.attempts) == ("FAILED", "HTTP_503", 2)
    assert r.error == "Gemini 호출 실패: HTTP 503"


@pytest.mark.parametrize("message,kind", [
    ("Gemini 호출 실패: ReadTimeout", "TIMEOUT"),
    ("Gemini 호출 실패: HTTP 429", "HTTP_429"),
    ("JSON이 아닌 답: 안녕", "BAD_JSON"),
    ("Gemini 답 없음 (차단 사유: SAFETY)", "BLOCKED"),
    ("Gemini가 답을 끝내지 못함: MAX_TOKENS", "CUT_OFF"),
    ("Gemini 호출 실패: ConnectError", "NETWORK"),
    ("뭔가 이상함", "OTHER"),
])
def test_error_kinds(message, kind):
    assert ai_log.error_kind(message) == kind


def test_saving_the_log_never_breaks_the_ai_feature(db):
    def broken():
        raise RuntimeError("DB 꺼짐")

    c = ai_log.LoggedClient(Fake(), feature="ASK", prompt_version="v1", team_id=None, user_id=None,
                            session_factory=broken)
    assert c.chat_json("s", "u", schema={}).data == {"ok": True}
    assert ai_log.logged(None, feature="ASK", prompt_version="v1") is None  # AI 꺼짐은 그대로


# ---------- 제공사 응답에서 토큰 꺼내기 ----------

@pytest.fixture
def gemini_post(monkeypatch):
    replies: list[httpx.Response] = []

    def post(url, **kwargs):
        return replies.pop(0)

    monkeypatch.setattr(llm_client.httpx, "post", post)
    monkeypatch.setattr(llm_client, "_sleep", lambda s: None)
    return replies


def _resp(status, body):
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://x"))


def test_gemini_usage_and_retry_count(gemini_post):
    body = ok_body() | {"usageMetadata": {"promptTokenCount": 812, "candidatesTokenCount": 64, "thoughtsTokenCount": 9}}
    gemini_post.extend([_resp(503, {}), _resp(200, body)])
    reply = GeminiClient(gemini_settings()).chat_json("s", "u", schema={})
    assert reply.usage == Usage(812, 64, 9) and reply.attempts == 2


def test_gemini_bad_json_failure_still_carries_tokens(gemini_post):
    body = ok_body(text="JSON 아님") | {"usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 3}}
    gemini_post.append(_resp(200, body))
    with pytest.raises(LlmError) as e:
        GeminiClient(gemini_settings()).chat_json("s", "u", schema={})
    assert e.value.usage == Usage(500, 3, None)


def test_gemini_http_failure_counts_attempts(gemini_post):
    gemini_post.extend([_resp(503, {}), _resp(503, {})])
    with pytest.raises(LlmError) as e:
        GeminiClient(gemini_settings()).chat_json("s", "u", schema={})
    assert e.value.attempts == 2 and e.value.usage is None


# ---------- 실제 기능에서 ----------

def test_chat_failure_is_logged_even_though_the_request_fails(client, project, people, monkeypatch, settings, db):
    """채팅이 502로 끝나도(부른 쪽이 실패) 기록은 따로 저장돼서 남음."""
    monkeypatch.setattr(settings, "LLM_PROVIDER", "fake")
    _consent(client, people["minjun"])
    monkeypatch.setattr(assistant, "get_client", lambda: Recorder(error="Gemini 호출 실패: ReadTimeout"))
    assert _ask(client, project, people["minjun"], "다음 회의 언제야?").status_code == 502
    monkeypatch.setattr(assistant, "get_client", lambda: Recorder(reply={"answer": "몰라요"}))
    assert _ask(client, project, people["minjun"], "다음 회의 언제야?").status_code == 200

    rows = _rows(db)
    assert [(r.feature, r.status, r.error_kind) for r in rows] == [("ASK", "FAILED", "TIMEOUT"), ("ASK", "OK", None)]
    assert {(r.team_id, r.user_id, r.prompt_version) for r in rows} == {(project["id"], people["minjun"].id, assistant.PROMPT_VERSION)}


def test_summary_by_feature_and_version(db, clock):
    for usage in (Usage(100, 10), Usage(300, 30)):
        ai_log.logged(Fake(usage), feature="ASK", prompt_version="v1", team_id=1).chat_json("s", "u", schema={})
    ai_log.logged(Fake(Usage(50, 5)), feature="ASK", prompt_version="v2", team_id=1).chat_json("s", "u", schema={})
    with pytest.raises(LlmError):
        ai_log.logged(Fake(error=LlmError("x: HTTP 503")), feature="ASK", prompt_version="v2").chat_json("s", "u", schema={})

    rows = {r["prompt_version"]: r for r in summarize(db)}
    assert rows["v1"]["calls"] == 2 and rows["v1"]["fail_rate"] == 0 and rows["v1"]["avg_in"] == 200
    assert rows["v1"]["avg_s"] == pytest.approx(1.25)
    assert rows["v2"]["calls"] == 2 and rows["v2"]["fail_rate"] == 0.5
    assert failures(db) == [("ASK", "HTTP_503", 1)]


# ---------- 기능별 기다리는 시간 (11/17) ----------

def test_timeout_per_feature(settings):
    g = GeminiClient(gemini_settings())
    assert (ai_log.logged(g, feature="JUDGE", prompt_version="v").inner._timeout, g._timeout_retries) == (10, 0)
    for feature, sec in (("ASK", 20), ("CRITERIA", 20), ("MEMORY", 40), ("PLAN", 40), ("OUTPUT", 40)):
        g = GeminiClient(gemini_settings())
        ai_log.logged(g, feature=feature, prompt_version="v")
        assert (g._timeout, g._timeout_retries) == (sec, 1), feature
    ai_log.logged(Fake(), feature="ASK", prompt_version="v")  # 기다리는 시간이 없는 가짜도 그대로


def test_gemini_retries_once_on_timeout(monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["timeout"])
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow")
        return _resp(200, ok_body())

    monkeypatch.setattr(llm_client.httpx, "post", post)
    g = GeminiClient(gemini_settings())
    ai_log.logged(g, feature="ASK", prompt_version="v")
    assert g.chat_json("s", "u", schema={}).attempts == 2 and calls == [20, 20]

    calls.clear()
    monkeypatch.setattr(llm_client.httpx, "post", lambda url, **kw: (calls.append(1), (_ for _ in ()).throw(httpx.ReadTimeout("x")))[1])
    g = GeminiClient(gemini_settings())
    ai_log.logged(g, feature="JUDGE", prompt_version="v")  # 판정은 바로 다시 안 함
    with pytest.raises(LlmError) as e:
        g.complete_json("s", "u", criteria=[], content="")
    assert len(calls) == 1 and e.value.attempts == 1 and ai_log.error_kind(str(e.value)) == "TIMEOUT"
