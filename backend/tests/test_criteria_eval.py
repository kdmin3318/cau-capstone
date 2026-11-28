"""완료 조건 평가 채점기 (evals/criteria, 11/28)."""

from evals.criteria import run_criteria as rc


def test_rule_problems():
    assert rc.rule_problems("서비스 3곳") == []
    assert "평가 말" in rc.rule_problems("꼼꼼하게 조사")
    assert "'~하기'로 끝남" in rc.rule_problems("설문 돌리기")
    assert rc.rule_problems("가" * 61) == ["60자 넘음"]


def test_score_suggest_and_review():
    sug = {"mode": "suggest", "must": [["#num", "서비스|앱"]], "must_not": [["대본"]]}
    r = rc.score(sug, {"suggestions": ["비슷한 앱 3곳", "앱마다 출처 링크", "발표 대본 초안"], "reviews": []})
    assert r["hits"] == 1 and r["overlap"] == [["대본"]] and not r["ok"]
    rev = {"mode": "review", "criteria": ["서비스 3곳", "꼼꼼하게 조사하기"], "checkable": [True, False]}
    r = rc.score(rev, {"suggestions": [], "reviews": [{"index": 1, "reason": "x", "rewrite": ["서비스마다 출처 링크"]}]})
    assert r["right"] == 2 and r["ok"]
    r = rc.score(rev, {"suggestions": [], "reviews": [{"index": 0, "reason": "x", "rewrite": []}]})
    assert r["false_alarm"] == 1 and r["missed"] == 1
    s = rc.summarize([{**r, "mode": "review"}])
    assert s["점검 정확도"] == 0 and s["억지로 고치게 함"] == 1 and s["놓친 조건"] == 1


def test_fake_run_does_not_crash(capsys):
    assert rc.main(["--fake", "--only", "S01,R01"]) == 0
    assert "점검 정확도" in capsys.readouterr().out
