"""작업 쪼개기 평가 채점기 (evals/split, 11/28)."""

from datetime import date

from evals.split import run_split as rs

CASE = {"start": "2026-11-17", "end": "2026-11-23", "must": [["경쟁|서비스"]], "must_not": [["대본"]]}


def _t(title, s, d, crit=("서비스 3곳", "서비스마다 출처 링크")):
    return {"title": title, "description": "", "start_date": s, "due_date": d, "criteria": list(crit)}


def test_good_split_passes():
    data = {"tasks": [_t("경쟁 서비스 조사", "2026-11-17", "2026-11-20"), _t("결과 정리", "2026-11-21", "2026-11-23")]}
    r = rs.score(CASE, data, date(2026, 11, 17))
    assert r["ok"], r["problems"]


def test_problems_are_caught():
    data = {"tasks": [_t("팀원1 경쟁 서비스 조사", "2026-11-10", "2026-11-30", ("꼼꼼하게 조사하기",)),
                      _t("발표 대본", "2026-11-17", "2026-11-18")]}
    r = rs.score(CASE, data, date(2026, 11, 17))
    assert not r["ok"] and r["assigned"] and r["overlap"] and r["date_ok"] == 1 and r["crit_ok"] == 1
    s = rs.summarize([r])
    assert s["통과한 사례"] == 0 and s["담당자를 정함"] == 1


def test_fake_run_does_not_crash(capsys):
    assert rs.main(["--fake", "--only", "P01"]) == 0
    assert "통과한 사례" in capsys.readouterr().out


def test_overlap_looks_at_titles_only():
    """12/2: 설명에 '당근마켓은 빼고'라고 쓴 건 겹침이 아님."""
    from datetime import date

    from evals.split.run_split import score

    case = {"start": "2026-12-01", "end": "2026-12-07", "must": [], "must_not": [["당근"]]}
    task = {"start_date": "2026-12-01", "due_date": "2026-12-02", "criteria": ["비교표 1장", "서비스 3곳"]}
    ok = score(case, {"tasks": [{**task, "title": "경쟁 앱 비교", "description": "당근마켓은 빼고 봐요."}] * 2},
               date(2026, 12, 1))
    bad = score(case, {"tasks": [{**task, "title": "당근마켓 다시 조사", "description": "다시 봐요."}] * 2},
                date(2026, 12, 1))
    assert not ok["overlap"] and bad["overlap"]
