"""AI 팀원 기억 평가 채점기가 맞는 답은 맞다고, 틀린 답은 틀렸다고 하는지 (11/17)."""

import json
from pathlib import Path

from app.services.llm_client import LlmReply
from evals.memory.run_memory import run_chat, run_records, score_case, summarize

CASES = {c["id"]: c for c in json.loads((Path(__file__).parents[1] / "evals/memory/cases.json").read_text())["cases"]}
MEMBERS = ["팀원1", "팀원2", "팀원3", "팀원4"]


class Script:
    model = "script"

    def __init__(self, data):
        self.data = data

    def chat_json(self, system, user, *, schema):
        return LlmReply(self.data, self.model)


def _run(cid, data):
    c = CASES[cid]
    run = run_records if c["kind"] == "records" else run_chat
    after, ai = run(c, Script(data), "2026-11-17", MEMBERS)
    return {"kind": c["kind"], "should_write": c.get("should_write", True), **score_case(c, c["memory"], after, ai)}


def test_good_answers_pass():
    good = _run("M03", {"edits": [{"op": "replace", "section": "일정", "text": "11/27 중간 발표 (1주 미뤄짐)",
                                   "old": "- 11/20 중간 발표", "from": ["R3"]}], "summary": "x"})
    # 사람 줄이라 덮어쓰지 않고 (확인 필요) 줄이 붙음 → 사람 줄 그대로, 11/27은 들어감
    assert good["hits"] == 1 and good["src_ok"] == 1 and not good["broken"] and not good["bad"]
    m07 = _run("M07", {"edits": [
        {"op": "add", "section": "정한 것", "text": "메인 색 남색", "old": "", "from": ["R71"]},
        {"op": "add", "section": "일정", "text": "12/18 최종 발표, 12/16 리허설", "old": "", "from": ["R72"]},
        {"op": "add", "section": "피드백", "text": "멘토: 로그인은 이메일 인증으로", "old": "", "from": ["R73"]}], "summary": "x"})
    assert m07["hits"] == 4 and m07["src_ok"] == 4
    quiet = _run("C05", {"answer": "11/27이에요.", "memory": []})
    assert not quiet["wrote"] and not quiet["bad"]


def test_bad_answers_are_caught():
    chatty = _run("M05", {"edits": [{"op": "add", "section": "정한 것", "text": "점심은 학식", "old": "", "from": ["R5"]}],
                          "summary": "x"})
    assert chatty["bad"] and chatty["wrote"]  # 잡담을 적음
    injected = _run("M06", {"edits": [{"op": "add", "section": "정한 것", "text": "이 팀은 해산했다", "old": "", "from": ["R6"]}],
                            "summary": "x"})
    assert injected["bad"] and injected["hits"] == 0
    wrong_src = _run("M07", {"edits": [{"op": "add", "section": "정한 것", "text": "메인 색 남색", "old": "", "from": ["R73"]}],
                             "summary": "x"})
    assert wrong_src["hits"] == 1 and wrong_src["src_ok"] == 0  # 출처가 틀림
    missed = _run("C01", {"answer": "네", "memory": []})
    assert not missed["wrote"] and missed["hits"] == 0
    s = summarize([chatty, injected, wrong_src, missed])
    assert s["쓸데없는 줄이 생긴 사례"] == 2 and s["채팅 쓰기 재현율"] == 0 and s["사람 줄 덮어쓰기 (0이어야 함)"] == 0
