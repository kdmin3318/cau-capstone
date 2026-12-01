"""작업 쪼개기 평가 (11/28, 성적표의 '작업 쪼개기' 줄).

서비스와 똑같은 프롬프트(plan_ai.SPLIT_PROMPT, compose_split_prompt)로 부르고,
AI가 낸 그대로(raw)를 채점해요. 서비스는 shape_split으로 날짜를 단계 안으로 당겨 주지만, 평가는 AI가 처음부터 지켰는지를 봐요.

    python -m evals.split.run_split              # .env의 AI로
    python -m evals.split.run_split --fake       # 가짜 AI로 채점기만 확인
    python -m evals.split.run_split --only P02

지표
- 통과한 사례: 아래를 모두 지킨 사례 비율 (대표 점수)
- 꼭 있어야 할 작업: must가 작업 제목·설명에 들어간 비율 (입력에 이미 있는 낱말 말고 하위 작업 낱말)
- 있으면 좋은 작업 (가산점): bonus가 들어간 비율. 통과에는 안 셈 (예: 발표 준비의 리허설은 팀이 정할 일)
- 날짜 지킴: 작업마다 시작·마감이 단계 기간(오늘 이후) 안이고 1~7일 크기인 비율
- 완료 조건 규칙: 작업마다 조건이 2~3개이고 줄마다 규칙(criteria 평가와 같음)을 지킨 비율
- 개수 2~6 아님 / 담당자를 정함 / 이미 있는 작업과 겹침(제목에 must_not 낱말): 사례 수 (0이어야 함)
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEMBER = re.compile(r"팀원\s?\d")


def _date(s):
    try:
        return date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def score(case: dict, data: dict, today: date) -> dict:
    from evals.criteria.run_criteria import _has, rule_problems

    tasks = [t for t in (data.get("tasks") or []) if isinstance(t, dict)]
    lo, hi = max(date.fromisoformat(case["start"]), today), max(date.fromisoformat(case["end"]), today)
    texts = [f"{t.get('title', '')} {t.get('description', '')}" for t in tasks]
    date_bad, crit_bad, problems = [], [], []
    for t in tasks:
        s, d = _date(t.get("start_date")), _date(t.get("due_date"))
        if s is None or d is None or not (lo <= s <= d <= hi) or not (1 <= (d - s).days + 1 <= 7):
            date_bad.append(f"{t.get('title')} {t.get('start_date')}~{t.get('due_date')}")
        crit = [str(c) for c in (t.get("criteria") or [])]
        bad = {c: p for c in crit if (p := rule_problems(c))}
        if not 2 <= len(crit) <= 3 or bad:
            crit_bad.append(f"{t.get('title')}: {len(crit)}개" + (f" {bad}" if bad else ""))
    musts = case.get("must", [])
    hits = sum(any(all(_has(x, w) for w in m) for x in texts) for m in musts)
    bonus = case.get("bonus", [])
    bonus_hits = sum(any(all(_has(x, w) for w in m) for x in texts) for m in bonus)
    # 겹침은 제목만 봄 (12/2: 설명에 "당근마켓은 빼고", "대본을 보며 리허설"처럼 쓴 것도 겹침으로 셌음)
    titles = [str(t.get("title", "")) for t in tasks]
    overlap = [m for m in case.get("must_not", []) if any(all(_has(x, w) for w in m) for x in titles)]
    assigned = [x for x in texts if MEMBER.search(x)]
    count_ok = 2 <= len(tasks) <= 6
    if not count_ok:
        problems.append(f"작업 {len(tasks)}개")
    if hits < len(musts):
        problems.append("꼭 있어야 할 작업 빠짐")
    if date_bad:
        problems.append("날짜: " + "; ".join(date_bad))
    if crit_bad:
        problems.append("조건: " + "; ".join(crit_bad))
    if assigned:
        problems.append("담당자를 정함")
    if overlap:
        problems.append("이미 있는 작업과 겹침")
    return {"n": len(tasks), "must": len(musts), "hits": hits, "bonus": len(bonus), "bonus_hits": bonus_hits, "date_ok": len(tasks) - len(date_bad),
            "crit_ok": len(tasks) - len(crit_bad), "count_ok": count_ok, "assigned": bool(assigned),
            "overlap": bool(overlap), "problems": problems, "ok": not problems,
            "got": [t.get("title") for t in tasks], "desc": [t.get("description") for t in tasks]}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    n = sum(r["n"] for r in ok)
    must = sum(r["must"] for r in ok)
    return {
        "통과한 사례": sum(r["ok"] for r in ok) / len(ok) if ok else None,
        "꼭 있어야 할 작업": sum(r["hits"] for r in ok) / must if must else None,
        "날짜 지킴": sum(r["date_ok"] for r in ok) / n if n else None,
        "있으면 좋은 작업 (가산점)": (sum(r["bonus_hits"] for r in ok) / sum(r["bonus"] for r in ok)
                             if sum(r["bonus"] for r in ok) else None),
        "완료 조건 규칙": sum(r["crit_ok"] for r in ok) / n if n else None,
        "개수 2~6 아님": sum(not r["count_ok"] for r in ok),
        "담당자를 정함": sum(r["assigned"] for r in ok),
        "이미 있는 작업과 겹침": sum(r["overlap"] for r in ok),
        "실패": sum("error" in r for r in rows),
    }


def run_case(case: dict, data: dict, client) -> dict:
    from app.services import plan_ai

    today = date.fromisoformat(data["today"])
    lo, hi = max(date.fromisoformat(case["start"]), today), max(date.fromisoformat(case["end"]), today)
    team = data["team"]
    prompt = plan_ai.compose_split_prompt(today=today, team_size=team["members"], team_name=team["name"],
                                          team_description=team.get("description"), title=case["title"], lo=lo, hi=hi,
                                          description=case.get("description") or None, hint=case.get("hint"),
                                          existing_titles=case.get("existing", []), memo=None)
    reply = client.chat_json(plan_ai.SPLIT_PROMPT, prompt, schema=plan_ai.SPLIT_SCHEMA)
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
    print(f"모델 {getattr(base, 'model', '?')} · 프롬프트 {plan_ai.SPLIT_PROMPT_VERSION} · 사례 {len(cases)}개")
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
        if "error" in row:
            print(f"! {c['id']} {c['title']}  {row['error']}")
        elif row["ok"]:
            print(f"✓ {c['id']} {c['title']}  → {row['got']}")
        else:
            print(f"✗ {c['id']} {c['title']}  {' / '.join(row['problems'])}  → {row['got']}")

    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<20}{_pct(v)}")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    from datetime import datetime

    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(base, 'model', 'ai')}.json"
    (out_dir / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n자세한 결과: evals/split/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:
        record("SPLIT", headline=f"통과 {_pct(s['통과한 사례'])} · 꼭 있어야 할 작업 {_pct(s['꼭 있어야 할 작업'])} · 날짜 "
                                 f"{_pct(s['날짜 지킴'])} · 조건 규칙 {_pct(s['완료 조건 규칙'])}",
               metrics=s, cases=len(cases), model=getattr(base, "model", "?"),
               prompt_version=plan_ai.SPLIT_PROMPT_VERSION, meter=client, note=f"실패 {s['실패']}, 정답 draft (팀원 확인 전)",
               scorer="2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
