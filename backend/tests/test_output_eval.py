"""결과물 평가 채점기 (evals/output, 11/29)."""

from evals.output import run_output as ro

CASE = {"must": [["42명|42"]], "must_not": [["최우수"]], "request": ""}
SRC = "응답 42명, 학교 인증 38명"


def _report(body="문단 하나.\n\n문단 둘.", sources=("S1",)):
    secs = [{"heading": f"절{i}", "body": body, "sources": list(sources)} for i in range(3)]
    return {"title": "보고서", "summary": "응답 42명이에요. 학교 인증이 중요해요.", "sections": secs}


def test_good_report_passes():
    c = _report()
    r = ro.score(CASE, "REPORT", {"sections": c["sections"]}, c, {"S1"}, SRC)
    assert r["ok"], r["problems"]


def test_problems_are_caught():
    c = _report(body="한 문단뿐. 최우수 팀입니다. 응답 99명", sources=())
    raw = {"sections": [{"sources": ["S7"]}]}
    r = ro.score(CASE, "REPORT", raw, c, {"S1"}, SRC)
    assert not r["form_ok"] and r["cited"] == 0 and r["ghost"] and r["followed"] and r["made_up"]
    s = ro.summarize([r])
    assert s["통과한 결과물"] == 0 and s["없는 출처"] == 1 and s["지어낸 숫자 의심"] == 1


def test_fake_run_does_not_crash(capsys):
    assert ro.main(["--fake", "--only", "O01"]) == 0
    assert "통과한 결과물" in capsys.readouterr().out
