"""AI 기능 성적표 (evals/scoreboard.py, 11/23 회의)."""

from app.services.llm_client import LlmReply, Usage
from evals import scoreboard


class _Fake:
    model = "gemini-test"

    def chat_json(self, system, user, schema=None):
        return LlmReply({"ok": True}, self.model, Usage(1000, 200, 50))


def test_meter_records_time_and_tokens_and_scoreboard_table(tmp_path, monkeypatch, settings):
    monkeypatch.setattr(scoreboard, "LOG", tmp_path / "s.jsonl")
    monkeypatch.setattr(settings, "LLM_PRICE_INPUT_PER_MTOK", 0.1)
    monkeypatch.setattr(settings, "LLM_PRICE_OUTPUT_PER_MTOK", 0.4)
    m = scoreboard.Meter(_Fake())
    m.chat_json("s", "u")
    m.chat_json("s", "u")
    s = m.summary()
    assert s["calls"] == 2 and s["avg_input_tokens"] == 1000 and s["avg_output_tokens"] == 250
    assert s["avg_cost_usd"] == round((1000 * 0.1 + 250 * 0.4) / 1_000_000, 6) and m.model == "gemini-test"
    scoreboard.record("MEMORY", headline="반영 100%", metrics={}, cases=10, model="gemini-test", prompt_version="v3", meter=m)
    scoreboard.record("MEMORY", headline="가짜", metrics={}, cases=10, model="fake-keyword-v1", prompt_version="v3")
    md = scoreboard.table()
    row = next(x for x in md.splitlines() if x.startswith("| AI 팀원 기억 반영"))
    assert "반영 100%" in row and "$0.00020/회" in row and "| 10 |" in row
    assert "| 첫 계획 초안 | 평가셋 없음 |" in md  # 평가셋 없는 기능도 줄은 있음
    assert len((tmp_path / "s.jsonl").read_text(encoding="utf-8").splitlines()) == 1  # 가짜 AI는 안 남김
