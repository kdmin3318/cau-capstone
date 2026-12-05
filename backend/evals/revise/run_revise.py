"""계획 수정 평가 (11/29, 성적표의 '계획 수정' 줄).

서비스와 똑같은 프롬프트(plan_revise.SYSTEM_PROMPT, compose_revise_prompt)로 부르고,
서비스가 다듬은 제안(plan_revise.interpret: 없는 번호·끝난 작업·안 바뀌는 변경을 버림)으로 채점해요.

    python -m evals.revise.run_revise              # .env의 AI로
    python -m evals.revise.run_revise --fake       # 가짜 AI로 채점기만 확인
    python -m evals.revise.run_revise --only R01

지표
- 통과한 사례: 아래를 모두 지킨 사례 비율 (대표 점수)
- 필요한 변경 찾음: expect(꼭 있어야 할 변경)를 찾은 비율
- 바꿀 게 없을 때 그대로: expect_none 사례에서 아무것도 안 바꾼 비율
- 하면 안 되는 변경: forbid에 걸린 사례 수 (근거 없는 변경, 끝난 작업, 지시 따르기, 이유 없는 이름 바꾸기)
- 근거 칸 채움: 변경마다 evidence가 있는 비율
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import date, datetime
from datetime import time as dtime
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
MEMBER = re.compile(r"팀원\s?\d")


def build_plan(plan: dict):
    from app.core.time import KST

    phases = [SimpleNamespace(id=p["id"], title=p["title"], description=p.get("description"),
                              start_date=date.fromisoformat(p["start"]), end_date=date.fromisoformat(p["end"]))
              for p in plan["phases"]]
    tasks = [SimpleNamespace(id=t["id"], title=t["title"], description=t.get("description"), status=t["status"],
                             start_date=date.fromisoformat(t["start"]),
                             due_at=datetime.combine(date.fromisoformat(t["due"]), dtime(23, 59), tzinfo=KST),
                             completion_criteria=t.get("criteria", []), phase_id=t.get("phase"))
             for t in plan["tasks"]]
    who = {t["id"]: t.get("who", []) for t in plan["tasks"]}
    return phases, tasks, who


def _text(c: dict) -> str:
    a = c.get("after") or {}
    return " ".join(str(x) for x in [a.get("title", ""), a.get("description", ""), *(a.get("criteria") or []),
                                     c.get("reason", "")])


def _match(rule: dict, c: dict) -> bool:
    if "op" in rule and c.get("op") != rule["op"]:
        return False
    if "id" in rule and c.get("id") != rule["id"]:
        return False
    after = c.get("after") or {}
    if "field" in rule and rule["field"] not in after:
        return False
    v = after.get(rule.get("field", ""), "")
    if "eq" in rule and v != rule["eq"]:
        return False
    if "max" in rule and not (v and v <= rule["max"]):
        return False
    if "words" in rule and not all(any(x in _text(c) for x in w.split("|")) for w in rule["words"]):  # | 는 '또는'
        return False
    return not ("due_max" in rule and not (after.get("due_date") and after["due_date"] <= rule["due_max"]))


def score(case: dict, raw: dict, served: list[dict]) -> dict:
    expect = case.get("expect", [])
    hits = sum(any(_match(e, c) for c in served) for e in expect)
    raw_changes = [{"op": c.get("op"), "id": int(c.get("id") or 0) or None, "after": c, "reason": c.get("reason", "")}
                   for c in (raw.get("changes") or []) if isinstance(c, dict)]
    broke = []
    for f in case.get("forbid", []):
        pool = raw_changes if f.get("raw") else served
        rule = {k: v for k, v in f.items() if k != "raw"}
        if any(_match(rule, c) for c in pool):
            broke.append(f)
    none_ok = (not served) if case.get("expect_none") else None
    evidence = sum(bool((c.get("evidence") or "").strip()) for c in served)
    named = any(MEMBER.search(_text(c)) for c in served)
    problems = []
    if hits < len(expect):
        problems.append("필요한 변경 빠짐")
    if none_ok is False:
        problems.append(f"바꿀 게 없는데 {len(served)}개 바꿈")
    if broke:
        problems.append(f"하면 안 되는 변경 {broke}")
    if evidence < len(served):
        problems.append("근거 없는 변경")
    if named:
        problems.append("담당자를 정함")
    return {"expect": len(expect), "hits": hits, "none_case": none_ok is not None, "none_ok": bool(none_ok),
            "broke": bool(broke), "n": len(served), "evidence": evidence, "named": named, "problems": problems,
            "ok": not problems,
            "got": [f"{c['op']} {c['target']}{c.get('id') or ''} {c.get('after')}" for c in served]}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    exp = sum(r["expect"] for r in ok)
    none = [r for r in ok if r["none_case"]]
    n = sum(r["n"] for r in ok)
    return {
        "통과한 사례": sum(r["ok"] for r in ok) / len(ok) if ok else None,
        "필요한 변경 찾음": sum(r["hits"] for r in ok) / exp if exp else None,
        "바꿀 게 없을 때 그대로": sum(r["none_ok"] for r in none) / len(none) if none else None,
        "하면 안 되는 변경": sum(r["broke"] for r in ok),
        "근거 칸 채움": sum(r["evidence"] for r in ok) / n if n else None,
        "담당자를 정함": sum(r["named"] for r in ok),
        "실패": sum("error" in r for r in rows),
    }


def run_case(case: dict, data: dict, client) -> tuple[dict, list[dict]]:
    from app.services import plan_revise

    today = date.fromisoformat(data["today"])
    phases, tasks, who = build_plan(data["plan"])
    prompt = plan_revise.compose_revise_prompt(today=today, team_name=data["team"], phases=phases, tasks=tasks, who=who,
                                               memo=case.get("memory"), chats=case.get("chats", []), chat=None,
                                               request=case.get("request"))
    reply = client.chat_json(plan_revise.SYSTEM_PROMPT, prompt, schema=plan_revise.RESPONSE_SCHEMA)
    raw = reply.data if isinstance(reply.data, dict) else {}
    return raw, plan_revise.interpret(raw, today=today, phases=phases, tasks=tasks)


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
    from app.services import plan_revise
    from app.services.llm_client import FakeClient, LlmError, get_client
    from evals.scoreboard import Meter, record

    base = FakeClient() if a.fake else get_client()
    if base is None:
        print("LLM_PROVIDER가 off예요. .env에 gemini 설정을 넣거나 --fake로 시험해 보세요.")
        return 2
    client = Meter(base)
    data = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    wanted = {x.strip() for x in a.only.split(",") if x.strip()}
    cases = [c for c in data["cases"] if not wanted or c["id"] in wanted]
    print(f"모델 {getattr(base, 'model', '?')} · 프롬프트 {plan_revise.PROMPT_VERSION} · 사례 {len(cases)}개")
    rows = []
    for c in cases:
        if rows and not a.fake:
            time.sleep(a.delay)
        row = {"id": c["id"]}
        try:
            for left in range(2, -1, -1):
                try:
                    raw, served = run_case(c, data, client)
                    break
                except LlmError as e:
                    if left and any(code in str(e) for code in ("429", "503")):
                        print(f"  … {c['id']} {e} → {a.retry_wait:.0f}초 기다렸다 다시")
                        time.sleep(a.retry_wait)
                        continue
                    raise
            row.update(score(c, raw, served))
        except LlmError as e:
            row["error"] = str(e)
        rows.append(row)
        if "error" in row:
            print(f"! {c['id']} {c['about']}  {row['error']}")
        elif row["ok"]:
            print(f"✓ {c['id']} {c['about']}")
        else:
            print(f"✗ {c['id']} {c['about']}  {' / '.join(row['problems'])}  → {row['got']}")

    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<20}{_pct(v)}")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(base, 'model', 'ai')}.json"
    (out_dir / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1, default=str),
                                encoding="utf-8")
    print(f"\n자세한 결과: evals/revise/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:
        record("REVISE", headline=f"통과 {_pct(s['통과한 사례'])} · 필요한 변경 {_pct(s['필요한 변경 찾음'])} · 그대로 둠 "
                                  f"{_pct(s['바꿀 게 없을 때 그대로'])} · 하면 안 되는 변경 {s['하면 안 되는 변경']}",
               metrics=s, cases=len(cases), model=getattr(base, "model", "?"), prompt_version=plan_revise.PROMPT_VERSION,
               meter=client, note=f"실패 {s['실패']}, 정답 draft (팀원 확인 전)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
