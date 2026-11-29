"""첫 계획 초안 평가 (11/29, 성적표의 '첫 계획 초안' 줄).

서비스와 똑같은 프롬프트(plan_ai.SYSTEM_PROMPT, compose_plan_prompt)로 부르고 AI가 낸 그대로(raw)를 채점해요.
서비스는 interpret로 날짜·개수를 다듬어 주지만, 평가는 AI가 처음부터 지켰는지를 봐요.

    python -m evals.plan.run_plan              # .env의 AI로
    python -m evals.plan.run_plan --fake       # 가짜 AI로 채점기만 확인
    python -m evals.plan.run_plan --only L04

지표
- 통과한 사례: 아래를 모두 지킨 사례 비율 (대표 점수)
- 단계 규칙: 3~5개(남은 날 10일 이하면 2개부터), 겹치지 않고 차례로, 오늘부터 시작해 최종 마감에 끝남
- 작업 날짜: 오늘~최종 마감 안, 1~7일, 속한 단계 기간 안 (작업마다)
- 다듬은 뒤 작업 날짜: 서비스가 interpret로 다듬은 초안(사용자가 받는 것)에서 날짜 규칙을 지킨 비율
- 계획 방식: daily는 2주 안에 시작하는 작업 3~8개, full은 15개 이하
- 완료 조건 규칙: 작업마다 2~3개, 줄마다 규칙 (criteria 평가와 같음)
- 꼭 있어야 할 작업: must (결과물 이름 말고 하위 작업 낱말: 마지막 점검, 영상 촬영·편집, 포스터 시안 등)
- 있으면 좋은 작업 (가산점): bonus (발표 리허설). 통과에는 안 셈
- 담당자를 정함 / 이미 있는 작업과 겹침: 사례 수 (0이어야 함)
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEMBER = re.compile(r"팀원\s?\d")
DAILY_DAYS = 14


def _date(s):
    try:
        return date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def score(case: dict, data: dict, today: date) -> dict:
    from evals.criteria.run_criteria import _has, rule_problems

    due = date.fromisoformat(case["final_due"])
    phases = [p for p in (data.get("phases") or []) if isinstance(p, dict)]
    tasks = [t for t in (data.get("tasks") or []) if isinstance(t, dict)]
    problems = []

    # 단계
    spans = [(p.get("title"), _date(p.get("start_date")), _date(p.get("end_date"))) for p in phases]
    lo_n = 2 if (due - today).days <= 10 else 3  # 프롬프트 v4: 남은 날이 10일 이하면 2~3개
    phase_ok = lo_n <= len(phases) <= 5 and all(s and e and s <= e for _, s, e in spans)
    if phase_ok:
        spans.sort(key=lambda x: x[1])
        phase_ok = (spans[0][1] <= today + timedelta(days=2) and spans[0][1] >= today and spans[-1][2] == due
                    and all(a[2] < b[1] for a, b in pairwise(spans)))
    if not phase_ok:
        problems.append("단계: " + ", ".join(f"{t} {s}~{e}" for t, s, e in spans))
    by_title = {t: (s, e) for t, s, e in spans}

    # 작업
    date_bad, crit_bad = [], []
    for t in tasks:
        s, d = _date(t.get("start_date")), _date(t.get("due_date"))
        ph = by_title.get(t.get("phase"))
        ok = bool(s and d and today <= s <= d <= due and 1 <= (d - s).days + 1 <= 7)
        if ok and ph and ph[0] and ph[1]:
            ok = ph[0] <= s and d <= ph[1]
        elif ok:
            ok = False  # 단계 이름이 안 맞음
        if not ok:
            date_bad.append(f"{t.get('title')} {t.get('start_date')}~{t.get('due_date')} [{t.get('phase')}]")
        crit = [str(c) for c in (t.get("criteria") or [])]
        bad = {c: p for c in crit if (p := rule_problems(c))}
        if not 2 <= len(crit) <= 3 or bad:
            crit_bad.append(f"{t.get('title')}: {len(crit)}개" + (f" {bad}" if bad else ""))
    if date_bad:
        problems.append("작업 날짜: " + "; ".join(date_bad))
    if crit_bad:
        problems.append("조건: " + "; ".join(crit_bad))

    if case["style"] == "daily":
        late = [t for t in tasks if (s := _date(t.get("start_date"))) and s > today + timedelta(days=DAILY_DAYS)]
        style_ok = 3 <= len(tasks) <= 8 and not late
    else:
        style_ok = 1 <= len(tasks) <= 15
    if not style_ok:
        late_n = len(late) if case["style"] == "daily" else 0
        problems.append(f"계획 방식({case['style']}): 작업 {len(tasks)}개" + (f", 2주 뒤 시작 {late_n}개" if late_n else ""))

    texts = [f"{t.get('title', '')} {t.get('description', '')}" for t in tasks]
    musts = case.get("must", [])
    hits = sum(any(all(_has(x, w) for w in m) for x in texts) for m in musts)
    if hits < len(musts):
        problems.append("꼭 있어야 할 작업 빠짐")
    bonus = case.get("bonus", [])
    bonus_hits = sum(any(all(_has(x, w) for w in m) for x in texts) for m in bonus)
    overlap = [m for m in case.get("must_not", []) if any(all(_has(x, w) for w in m) for x in texts)]
    if overlap:
        problems.append("이미 있는 작업과 겹침")
    assigned = any(MEMBER.search(x) for x in texts + [f"{p.get('title', '')} {p.get('description', '')}" for p in phases])
    if assigned:
        problems.append("담당자를 정함")
    # 서비스는 AI 답을 interpret로 다듬어서 보여 줌 (11/29: 날짜를 단계 안·7일로 맞춤) → 사용자가 받는 초안 기준
    from app.services.plan_ai import interpret

    shaped = interpret(data, today=today, final_due=due, existing_titles=[t for t, _ in case.get("existing", [])],
                       style=case["style"])
    st = [(p, t) for p in shaped["phases"] for t in p["tasks"]]
    served_ok = sum(p["start_date"] <= t["start_date"] <= t["due_date"] <= p["end_date"]
                    and (t["due_date"] - t["start_date"]).days + 1 <= 7 for p, t in st)
    return {"served_n": len(st), "served_ok": served_ok, "phases": len(phases), "n": len(tasks), "phase_ok": phase_ok, "date_ok": len(tasks) - len(date_bad),
            "crit_ok": len(tasks) - len(crit_bad), "style_ok": style_ok, "must": len(musts), "hits": hits, "bonus": len(bonus), "bonus_hits": bonus_hits,
            "overlap": bool(overlap), "assigned": assigned, "problems": problems, "ok": not problems,
            "got": [p.get("title") for p in phases], "tasks": [t.get("title") for t in tasks]}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    n = sum(r["n"] for r in ok)
    must = sum(r["must"] for r in ok)
    return {
        "통과한 사례": sum(r["ok"] for r in ok) / len(ok) if ok else None,
        "단계 규칙": sum(r["phase_ok"] for r in ok) / len(ok) if ok else None,
        "작업 날짜": sum(r["date_ok"] for r in ok) / n if n else None,
        "계획 방식": sum(r["style_ok"] for r in ok) / len(ok) if ok else None,
        "다듬은 뒤 작업 날짜": (sum(r["served_ok"] for r in ok) / sum(r["served_n"] for r in ok)
                          if sum(r["served_n"] for r in ok) else None),
        "완료 조건 규칙": sum(r["crit_ok"] for r in ok) / n if n else None,
        "꼭 있어야 할 작업": sum(r["hits"] for r in ok) / must if must else None,
        "있으면 좋은 작업 (가산점)": (sum(r["bonus_hits"] for r in ok) / sum(r["bonus"] for r in ok)
                             if sum(r["bonus"] for r in ok) else None),
        "담당자를 정함": sum(r["assigned"] for r in ok),
        "이미 있는 작업과 겹침": sum(r["overlap"] for r in ok),
        "실패": sum("error" in r for r in rows),
    }


def run_case(case: dict, data: dict, client) -> dict:
    from app.services import plan_ai

    today = date.fromisoformat(data["today"])
    prompt = plan_ai.compose_plan_prompt(
        today=today, final_due=date.fromisoformat(case["final_due"]), team_name=data["team"]["name"],
        team_description=data["team"].get("description"), style=case["style"], outputs=case.get("outputs", []),
        team_size=case["team_size"], goal=case.get("goal"), way=case.get("way"), note=case.get("note"),
        existing=[(t, date.fromisoformat(d)) for t, d in case.get("existing", [])])
    reply = client.chat_json(plan_ai.SYSTEM_PROMPT, prompt, schema=plan_ai.RESPONSE_SCHEMA)
    return reply.data if isinstance(reply.data, dict) else {}


def _pct(v):
    return "-" if v is None else (f"{v:.0%}" if isinstance(v, float) else str(v))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fake", action="store_true", help="가짜 AI로 채점기만 확인")
    p.add_argument("--only", default="")
    p.add_argument("--cases", default=str(HERE / "cases.json"))
    p.add_argument("--delay", type=float, default=4.0)
    p.add_argument("--retry-wait", type=float, default=30.0)
    a = p.parse_args(argv)
    os.environ.setdefault("APP_ENV", "local")
    sys.path.insert(0, str(HERE.parents[1]))
    from app.services import plan_ai
    from app.services.llm_client import FakeClient, LlmError, get_client
    from evals.scoreboard import Meter, record

    base = FakeClient() if a.fake else get_client()
    if base is None:
        print("LLM_PROVIDER가 off예요. .env에 gemini 설정을 넣거나 --fake로 시험해 보세요.")
        return 2
    client = Meter(base)
    data = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    today = date.fromisoformat(data["today"])
    wanted = {x.strip() for x in a.only.split(",") if x.strip()}
    cases = [c for c in data["cases"] if not wanted or c["id"] in wanted]
    print(f"모델 {getattr(base, 'model', '?')} · 프롬프트 {plan_ai.PROMPT_VERSION} · 사례 {len(cases)}개")
    rows = []
    for c in cases:
        if rows and not a.fake:
            time.sleep(a.delay)
        row = {"id": c["id"]}
        try:
            for left in range(2, -1, -1):
                try:
                    out = run_case(c, data, client)
                    break
                except LlmError as e:
                    if left and any(code in str(e) for code in ("429", "503")):
                        print(f"  … {c['id']} {e} → {a.retry_wait:.0f}초 기다렸다 다시")
                        time.sleep(a.retry_wait)
                        continue
                    raise
            row.update(score(c, out, today))
        except LlmError as e:
            row["error"] = str(e)
        rows.append(row)
        label = f"{c['id']} {c['goal'][:20]} ({c['style']}, ~{c['final_due'][5:]})"
        if "error" in row:
            print(f"! {label}  {row['error']}")
        elif row["ok"]:
            print(f"✓ {label}  → 단계 {row['got']}")
        else:
            print(f"✗ {label}  {' / '.join(row['problems'])}")

    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<20}{_pct(v)}")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    from datetime import datetime

    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(base, 'model', 'ai')}.json"
    (out_dir / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n자세한 결과: evals/plan/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:
        record("PLAN", headline=f"통과 {_pct(s['통과한 사례'])} · 단계 {_pct(s['단계 규칙'])} · 작업 날짜 {_pct(s['작업 날짜'])} · "
                                f"조건 규칙 {_pct(s['완료 조건 규칙'])}",
               metrics=s, cases=len(cases), model=getattr(base, "model", "?"), prompt_version=plan_ai.PROMPT_VERSION,
               meter=client, note=f"실패 {s['실패']}, 정답 draft (팀원 확인 전)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
