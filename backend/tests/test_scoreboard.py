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
    assert "반영 100%" in row and "$0.00020/회" in row and "| 22 |" in row
    assert "| 결과물 (보고서·PPT) |" in md  # 기록이 없는 기능도 줄은 있음
    assert len((tmp_path / "s.jsonl").read_text(encoding="utf-8").splitlines()) == 1  # 가짜 AI는 안 남김


def _row(score, *, version="v3", cases=10, at="2026-11-27T10:00+09:00"):
    return {"at": at, "key": "MEMORY", "headline": f"반영 {score:.0%}", "metrics": {"반영 재현율": score},
            "cases": cases, "model": "gemini-test", "prompt_version": version}


def test_stability_needs_three_same_condition_runs():
    rows = [_row(0.9), _row(0.92)]
    st = scoreboard.stability(rows, rows[-1])
    assert st["runs"] == 2 and st["verdict"].startswith("3번")
    rows.append(_row(0.94))
    assert scoreboard.stability(rows, rows[-1])["verdict"] == "안정"  # 90~94%, 4%p
    rows.append(_row(0.8))
    st = scoreboard.stability(rows, rows[-1])
    assert st["verdict"] == "흔들림" and st["min"] == 0.8
    # 프롬프트를 고치거나 문제를 늘리면 처음부터
    assert scoreboard.stability(rows + [_row(0.9, version="v4")], _row(0.9, version="v4"))["runs"] == 1
    assert scoreboard.stability(rows + [_row(0.9, cases=14)], _row(0.9, cases=14))["runs"] == 1


def test_stability_flags_perfect_and_shows_in_table(tmp_path, monkeypatch):
    monkeypatch.setattr(scoreboard, "LOG", tmp_path / "s.jsonl")
    import json
    with (tmp_path / "s.jsonl").open("w", encoding="utf-8") as f:
        for _ in range(3):
            f.write(json.dumps(_row(1.0), ensure_ascii=False) + "\n")
    row = next(x for x in scoreboard.table().splitlines() if x.startswith("| AI 팀원 기억 반영"))
    assert row.endswith("| 3번 평균 100% (100%~100%) · 안정 · 계속 만점이라 문제를 더 어렵게 |")


def test_run_all_rejects_unknown_name():
    import pytest

    from evals import run_all
    with pytest.raises(SystemExit):
        run_all.main(["--only", "nope"])


def test_run_all_stops_when_nothing_gets_recorded(tmp_path, monkeypatch):
    from evals import run_all
    monkeypatch.setattr(run_all, "LOG", tmp_path / "s.jsonl")
    calls = []
    monkeypatch.setattr(run_all.subprocess, "call", lambda cmd: calls.append(cmd) or 0)
    assert run_all.main(["--times", "3", "--pause", "0"]) == 0
    # 평가 2개가 연달아 성적표에 안 남으면 멈추고 표만 만듦 (9번 + 표 대신 2번 + 표)
    assert len(calls) == 3 and calls[-1][-1] == "evals.scoreboard"


def test_pass_rate_allows_one_case_difference():
    """12/2: 문제 16개면 하나가 6%p → 한 문제 차이는 안정, 두 문제 차이는 흔들림."""
    rows = [{"key": "PLAN", "prompt_version": "v", "model": "m", "cases": 16, "metrics": {"통과한 사례": x}}
            for x in (10 / 16, 11 / 16, 10 / 16)]
    assert scoreboard.stability(rows, rows[-1])["verdict"] == "안정"
    rows.append({**rows[0], "metrics": {"통과한 사례": 12 / 16}})
    assert scoreboard.stability(rows, rows[-1])["verdict"] == "흔들림"


def test_stability_does_not_mix_scorers():
    rows = [{"key": "SPLIT", "prompt_version": "v", "model": "m", "cases": 20, "metrics": {"통과한 사례": 0.7}}] * 3
    new = {**rows[0], "metrics": {"통과한 사례": 0.9}, "scorer": "2"}
    assert scoreboard.stability(rows + [new], new)["runs"] == 1
