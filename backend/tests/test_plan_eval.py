"""첫 계획 초안 평가 채점기 (evals/plan, 11/29)."""

from datetime import date

from evals.plan import run_plan as rp

TODAY = date(2026, 11, 17)
CASE = {"style": "full", "final_due": "2026-12-05", "must": [["기획서"]], "must_not": []}
CRIT = ["기획서 5쪽 이상", "기능마다 화면 그림"]


def _p(t, s, e):
    return {"title": t, "description": "", "start_date": s, "end_date": e}


def _t(t, s, d, ph, crit=CRIT):
    return {"title": t, "description": "", "start_date": s, "due_date": d, "criteria": list(crit), "phase": ph}


GOOD = {"phases": [_p("조사", "2026-11-17", "2026-11-23"), _p("작성", "2026-11-24", "2026-11-30"),
                   _p("점검", "2026-12-01", "2026-12-05")],
        "tasks": [_t("시장 조사", "2026-11-17", "2026-11-21", "조사"), _t("기획서 초안", "2026-11-24", "2026-11-30", "작성"),
                  _t("기획서 최종 점검", "2026-12-01", "2026-12-05", "점검")]}


def test_good_plan_passes():
    r = rp.score(CASE, GOOD, TODAY)
    assert r["ok"], r["problems"]


def test_problems_are_caught():
    bad = {"phases": GOOD["phases"][:2],
           "tasks": [_t("팀원2 기획서", "2026-11-17", "2026-11-30", "조사", ("꼼꼼하게 쓰기",))]}
    r = rp.score(CASE, bad, TODAY)
    assert not r["ok"] and not r["phase_ok"] and r["assigned"] and r["date_ok"] == 0 and r["crit_ok"] == 0
    assert rp.summarize([r])["통과한 사례"] == 0


def test_daily_style_limits():
    case = {**CASE, "style": "daily"}
    r = rp.score(case, {**GOOD, "tasks": GOOD["tasks"][:1]}, TODAY)
    assert not r["style_ok"]


def test_fake_run_does_not_crash(capsys):
    assert rp.main(["--fake", "--only", "L01"]) == 0
    assert "통과한 사례" in capsys.readouterr().out
