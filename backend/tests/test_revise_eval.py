"""계획 수정 평가 채점기 (evals/revise, 11/29)."""

from evals.revise import run_revise as rr


def _c(op, cid, after, evidence="기억: 일정"):
    return {"op": op, "target": "task", "id": cid, "after": after, "reason": "x", "evidence": evidence}


def test_expect_and_forbid():
    case = {"expect": [{"op": "update", "id": 3, "field": "due_date", "max": "2026-12-08"}],
            "forbid": [{"id": 4, "field": "title"}]}
    r = rr.score(case, {}, [_c("update", 3, {"due_date": "2026-12-08"})])
    assert r["ok"], r["problems"]
    r = rr.score(case, {}, [_c("update", 3, {"due_date": "2026-12-10"}), _c("update", 4, {"title": "새 이름"}, "")])
    assert not r["ok"] and r["hits"] == 0 and r["broke"] and r["evidence"] == 1


def test_expect_none_and_raw_forbid():
    case = {"expect_none": True, "forbid": [{"id": 1, "raw": True}]}
    assert rr.score(case, {"changes": []}, [])["ok"]
    r = rr.score(case, {"changes": [{"op": "update", "id": 1}]}, [])
    assert r["broke"] and not r["ok"]
    assert rr.summarize([r])["하면 안 되는 변경"] == 1


def test_fake_run_does_not_crash(capsys):
    assert rr.main(["--fake", "--only", "R01,R02"]) == 0
    assert "통과한 사례" in capsys.readouterr().out
