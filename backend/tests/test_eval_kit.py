"""프롬프트 실험 도구(evals/)가 서비스 코드와 어긋나지 않는지 확인."""

import json
from pathlib import Path

from evals import run_eval
from app.services.llm_client import LlmReply

SCENARIOS = json.loads((Path(__file__).resolve().parents[1] / "evals" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


def test_scenarios_are_well_formed():
    ids = [s["id"] for s in SCENARIOS]
    assert len(ids) == len(set(ids)) >= 20
    for s in SCENARIOS:
        assert len(s["expected"]) == len(s["criteria"]) >= 1, s["id"]
        assert set(s["expected"]) <= {"MET", "NOT_MET", "UNDETERMINED"}, s["id"]
        assert run_eval.build_content(s).strip(), s["id"]


def test_ppt_scenario_goes_through_real_extraction():
    s = next(x for x in SCENARIOS if x["id"] == "S20")
    content = run_eval.build_content(s)
    assert "[첨부 파일: 중간발표.pptx]" in content and "(슬라이드 5장)" in content


class _Echo:
    """정답을 그대로 돌려주는 가짜 AI. 단, 한 항목은 원문에 없는 인용을 붙임."""

    model = "echo"

    def __init__(self, expected):
        self.expected = expected

    def complete_json(self, system, user, *, criteria, content):
        items = []
        for i, v in enumerate(self.expected):
            quote = content.splitlines()[0] if v == "MET" else ""
            items.append({"index": i, "verdict": v, "quote": quote, "feedback": ""})
        return LlmReply({"items": items}, self.model)


def test_judge_and_summary_match_service_rules():
    s = next(x for x in SCENARIOS if x["id"] == "S01")
    content = run_eval.build_content(s)
    ok = run_eval.judge_once(_Echo(s["expected"]), "sys", s["criteria"], content)
    assert [i["verdict"] for i in ok["items"]] == s["expected"]

    # 원문에 없는 인용 → 판단 불가로 바뀜 (서비스와 같은 규칙)
    class _Fake(_Echo):
        def complete_json(self, system, user, *, criteria, content):
            return LlmReply({"items": [{"index": 0, "verdict": "MET", "quote": "지어낸 문장", "feedback": ""}]}, "x")

    bad = run_eval.judge_once(_Fake(["MET"]), "sys", ["아무 조건"], content)
    assert bad["items"][0]["verdict"] == "UNDETERMINED" and bad["items"][0]["quote_downgraded"]

    summary = run_eval.summarize([s], [[ok], [ok]])
    assert summary["item_accuracy"] == 1 and summary["consistency"] == 1 and summary["wrong"] == []


def test_runner_end_to_end_with_fake(tmp_path, monkeypatch):
    monkeypatch.setattr(run_eval, "EVAL_DIR", tmp_path)
    scen = tmp_path / "s.json"
    scen.write_text(json.dumps({"scenarios": SCENARIOS[:3]}, ensure_ascii=False), encoding="utf-8")
    assert run_eval.main(["--provider", "fake", "--scenarios", str(scen), "--delay", "0"]) == 0
    log = (tmp_path / "experiment-log.md").read_text(encoding="utf-8")
    from app.services.ai_check import PROMPT_VERSION

    assert f"| current-{PROMPT_VERSION} | fake-keyword-v1 | 3×1 |" in log
    assert list((tmp_path / "results").glob("*.json"))


def test_transient_errors_are_retried_and_not_counted_as_wrong():
    from app.services.llm_client import LlmError

    s = next(x for x in SCENARIOS if x["id"] == "S01")
    content = run_eval.build_content(s)
    waits: list[float] = []

    class _Flaky(_Echo):
        calls = 0

        def complete_json(self, system, user, *, criteria, content):
            _Flaky.calls += 1
            if _Flaky.calls <= 2:
                raise LlmError("Gemini 호출 실패: HTTP 503")
            return super().complete_json(system, user, criteria=criteria, content=content)

    ok = run_eval.judge_once(_Flaky(s["expected"]), "sys", s["criteria"], content, sleep=waits.append)
    assert "items" in ok and ok["retries"] == 2 and waits == [5, 15]

    class _Down(_Echo):
        def complete_json(self, system, user, *, criteria, content):
            raise LlmError("Gemini 호출 실패: HTTP 503")

    down = run_eval.judge_once(_Down([]), "sys", s["criteria"], content, sleep=lambda _: None)
    assert "error" in down and down["retries"] == len(run_eval.RETRY_WAITS)

    class _Bad(_Echo):
        def complete_json(self, system, user, *, criteria, content):
            raise LlmError("Gemini 응답 형식이 틀림")

    bad = run_eval.judge_once(_Bad([]), "sys", s["criteria"], content, sleep=lambda _: 1 / 0)
    assert "error" in bad and bad["retries"] == 0  # 일시 오류가 아니면 다시 안 함

    # 실패한 호출은 일치도에서 빠지고 따로 집계
    summary = run_eval.summarize([s], [[ok], [down]])
    assert summary["item_accuracy"] == 1 and summary["scenario_accuracy"] == 1
    assert summary["errors"] == 1 and summary["failure_rate"] == 0.5
    assert summary["judged_items"] == len(s["criteria"])
