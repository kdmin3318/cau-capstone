"""완료 조건 추천·점검 평가 (11/28, 성적표의 '완료 조건 추천·점검' 줄).

서비스와 똑같은 프롬프트·스키마·다듬기(criteria_ai.compose_prompt / interpret)를 그대로 써서 정답(cases.json)과 비교해요.
- suggest: 조건이 비어 있는 작업에 추천 → 규칙을 지켰나, 꼭 있어야 할 조건이 있나, 다른 작업과 겹치지 않나
- review: 팀이 적은 조건을 점검 → '확인할 수 있다/없다'가 사람 정답과 같은가

    python -m evals.criteria.run_criteria              # .env의 AI로
    python -m evals.criteria.run_criteria --fake       # 가짜 AI로 채점기만 확인
    python -m evals.criteria.run_criteria --only R01,S08

지표
- 점검 정확도: review 조건마다 AI가 고르는 '확인 가능/어려움'이 정답과 같은 비율 (대표 점수)
- 억지로 고치게 함: 확인할 수 있는 조건인데 AI가 어렵다고 한 비율 (낮아야 함)
- 놓친 조건: 확인할 수 없는 조건인데 AI가 괜찮다고 한 비율 (낮아야 함)
- 추천 규칙 지킴: 추천·바꿀 문장 줄마다 규칙(60자 이내, 평가 말 없음, '~하기'로 끝나지 않음)을 지킨 비율
- 꼭 있어야 할 조건: suggest 사례의 must가 추천에 들어간 비율
- 다른 작업과 겹침: must_not 낱말이 든 추천이 나온 사례 수
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

VAGUE = ("꼼꼼", "열심히", "충분히", "깔끔", "보기 좋게", "성실")
VAGUE_RE = re.compile(r"(^|\s)잘(\s|$)")
ACTION_END = re.compile(r"((하|리|우|보|쓰|받|들|내|주|가|오|치|키|두|추|누|르|기)기|하자|한다|합니다|해요)$")  # 조사하기·돌리기처럼 행동으로 끝남
NOUN_GI = ("기기",)  # 표기·후기·크기는 위 글자 뒤가 아니라 처음부터 안 걸림
MAX_LEN = 60


def rule_problems(line: str) -> list[str]:
    """criteria_rules를 글자로 확인할 수 있는 부분만."""
    out = []
    if len(line) > MAX_LEN:
        out.append(f"{MAX_LEN}자 넘음")
    if any(w in line for w in VAGUE) or VAGUE_RE.search(line):
        out.append("평가 말")
    if ACTION_END.search(line.strip()) and not line.strip().endswith(NOUN_GI):
        out.append("'~하기'로 끝남")
    return out


def _has(text: str, word: str) -> bool:
    if word == "#num":
        return bool(re.search(r"\d", text))
    return any(w in text for w in word.split("|"))


def _line_has(lines: list[str], words: list[str]) -> bool:
    return any(all(_has(x, w) for w in words) for x in lines)


def score(case: dict, result: dict) -> dict:
    if case["mode"] == "suggest":
        lines = result["suggestions"]
        bad = {x: p for x in lines if (p := rule_problems(x))}
        musts = case.get("must", [])
        hits = sum(_line_has(lines, m) for m in musts)
        overlap = [m for m in case.get("must_not", []) if _line_has(lines, m)]
        count_ok = 2 <= len(lines) <= 5
        return {"lines": len(lines), "rule_bad": len(bad), "bad": bad, "must": len(musts), "hits": hits,
                "overlap": overlap, "count_ok": count_ok,
                "ok": not bad and hits == len(musts) and not overlap and count_ok, "got": lines}
    flagged = {r["index"] for r in result["reviews"]}
    pred = [i not in flagged for i in range(len(case["criteria"]))]
    truth = case["checkable"]
    rewrites = [x for r in result["reviews"] for x in r.get("rewrite", [])]
    bad = {x: p for x in rewrites if (p := rule_problems(x))}
    wrong = [i for i, (p, t) in enumerate(zip(pred, truth, strict=True)) if p != t]
    return {"n": len(truth), "right": len(truth) - len(wrong),
            "false_alarm": sum(t and not p for p, t in zip(pred, truth, strict=True)),
            "missed": sum((not t) and p for p, t in zip(pred, truth, strict=True)),
            "n_ok": sum(truth), "n_bad": len(truth) - sum(truth),
            "lines": len(rewrites), "rule_bad": len(bad), "bad": bad, "wrong": wrong, "ok": not wrong and not bad,
            "got": {r["index"]: r["reason"] for r in result["reviews"]}}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    rev = [r for r in ok if r["mode"] == "review"]
    sug = [r for r in ok if r["mode"] == "suggest"]
    n = sum(r["n"] for r in rev)
    n_ok = sum(r["n_ok"] for r in rev)
    n_bad = sum(r["n_bad"] for r in rev)
    lines = sum(r["lines"] for r in ok)
    must = sum(r["must"] for r in sug)
    return {
        "점검 정확도": sum(r["right"] for r in rev) / n if n else None,
        "억지로 고치게 함": sum(r["false_alarm"] for r in rev) / n_ok if n_ok else None,
        "놓친 조건": sum(r["missed"] for r in rev) / n_bad if n_bad else None,
        "추천 규칙 지킴": (lines - sum(r["rule_bad"] for r in ok)) / lines if lines else None,
        "꼭 있어야 할 조건": sum(r["hits"] for r in sug) / must if must else None,
        "다른 작업과 겹침": sum(bool(r["overlap"]) for r in sug),
        "개수 3~5 아님": sum(not r["count_ok"] for r in sug),
        "실패": sum("error" in r for r in rows),
    }


def run_case(case: dict, team: dict, client) -> dict:
    from app.services import criteria_ai

    criteria = case.get("criteria", [])
    prompt = criteria_ai.compose_prompt(team_name=team["name"], team_description=team.get("description"),
                                        member_count=team.get("members"), title=case["title"],
                                        description=case.get("description") or None, criteria=criteria,
                                        others=case.get("others", []))
    reply = client.chat_json(criteria_ai.SYSTEM_PROMPT, prompt, schema=criteria_ai.RESPONSE_SCHEMA)
    return criteria_ai.interpret(reply.data if isinstance(reply.data, dict) else {}, criteria)


def _pct(v):
    return "-" if v is None else (f"{v:.0%}" if isinstance(v, float) else str(v))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fake", action="store_true", help="가짜 AI로 채점기만 확인")
    p.add_argument("--only", default="")
    p.add_argument("--cases", default=str(HERE / "cases.json"))
    p.add_argument("--delay", type=float, default=4.0, help="사례 사이 쉬는 초")
    p.add_argument("--retry-wait", type=float, default=30.0, help="429·503이면 기다렸다 다시 하는 초")
    a = p.parse_args(argv)
    os.environ.setdefault("APP_ENV", "local")
    sys.path.insert(0, str(HERE.parents[1]))
    from app.services import criteria_ai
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
    print(f"모델 {getattr(base, 'model', '?')} · 프롬프트 {criteria_ai.PROMPT_VERSION} · 사례 {len(cases)}개")
    rows = []
    for c in cases:
        if rows and not a.fake:
            time.sleep(a.delay)
        row = {"id": c["id"], "mode": c["mode"]}
        try:
            for left in range(2, -1, -1):
                try:
                    result = run_case(c, data["team"], client)
                    break
                except LlmError as e:
                    if left and any(code in str(e) for code in ("429", "503")):
                        print(f"  … {c['id']} {e} → {a.retry_wait:.0f}초 기다렸다 다시")
                        time.sleep(a.retry_wait)
                        continue
                    raise
            row.update(score(c, result))
        except LlmError as e:
            row["error"] = str(e)
        rows.append(row)
        if "error" in row:
            print(f"! {c['id']} {c['title']}  {row['error']}")
        elif row["ok"]:
            print(f"✓ {c['id']} {c['title']}")
        elif c["mode"] == "suggest":
            why = []
            if row["bad"]:
                why.append("규칙: " + "; ".join(f"'{k}' {', '.join(v)}" for k, v in row["bad"].items()))
            if row["hits"] < row["must"]:
                why.append("꼭 있어야 할 조건 빠짐")
            if row["overlap"]:
                why.append("다른 작업과 겹침")
            if not row["count_ok"]:
                why.append(f"{row['lines']}개")
            print(f"✗ {c['id']} {c['title']}  {' / '.join(why)}  → 추천: {row['got']}")
        else:
            wrong = ", ".join(f"[{i}] '{c['criteria'][i]}' 정답 {'확인 가능' if c['checkable'][i] else '어려움'}"
                              for i in row["wrong"])
            print(f"✗ {c['id']} {c['title']}  {wrong}" + (f"  · 바꿀 문장 규칙: {row['bad']}" if row["bad"] else ""))

    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<20}{_pct(v)}")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    from datetime import datetime

    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(base, 'model', 'ai')}.json"
    (out / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n자세한 결과: evals/criteria/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:
        record("CRITERIA", headline=f"점검 {_pct(s['점검 정확도'])} · 추천 규칙 {_pct(s['추천 규칙 지킴'])} · 꼭 있어야 할 조건 "
                                    f"{_pct(s['꼭 있어야 할 조건'])}",
               metrics=s, cases=len(cases), model=getattr(base, "model", "?"), prompt_version=criteria_ai.PROMPT_VERSION,
               meter=client, note=f"실패 {s['실패']}, 정답 draft (팀원 확인 전)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
