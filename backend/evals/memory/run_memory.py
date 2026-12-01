"""AI 팀원 기억 평가 (11/17, evals/metrics.md 6번).

서비스와 똑같은 프롬프트·스키마·적용 함수(memory.apply_edits)를 그대로 써서, 정답(cases.json)과 비교해요.
- records: 새 기록을 읽고 기억 고치기 ('지금 반영')
- chat: 채팅 중 기억에 적을지 판단 (assistant 프롬프트의 memory 칸). previous로 앞 대화를 줄 수 있음 ('ㅇㅋ 반영하자')

    python -m evals.memory.run_memory              # .env의 AI (gemini)로
    python -m evals.memory.run_memory --fake       # 가짜 AI로 채점기만 확인
    python -m evals.memory.run_memory --repeat 3 --only M03,C08
    python -m evals.memory.run_memory --delay 6     # 사례 사이 6초 쉬기 (기본 4초)

11/21: Gemini 무료 한도(분당 요청 수)에 걸려 HTTP 429가 19번 남 → 사례 사이에 쉬고(--delay),
429·503이면 30초 기다렸다가 2번까지 다시 해 봄. 그래도 실패하면 '!'(점수에서 빠짐)

지표
- 반영 재현율: must 중 기억에 들어간 비율 (칸까지 맞아야)
- 출처 정확도: 들어간 must 중 그 줄의 출처가 정답 기록인 비율 (records만)
- 쓸데없는 줄: must_not에 걸린 줄이 생긴 사례 수
- 사람 줄 덮어쓰기: keep 줄이 바뀌거나 사라진 사례 수 → 0이어야 함 (코드가 막음)
- 채팅 쓰기 재현율: 적어야 하는 대화에서 적은 비율 / 잘못 쓴 비율: 적으면 안 되는 대화에서 적은 비율
- 조언 맞게 한 비율 (11/21): 방법을 물으면 advice를 쓰고, 사실만 물으면 안 쓰는지
"""

import argparse
import json
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fake", action="store_true", help="가짜 AI로 채점기만 확인")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--only", default="")
    p.add_argument("--cases", default=str(HERE / "cases.json"))
    p.add_argument("--delay", type=float, default=4.0, help="사례 사이 쉬는 초 (Gemini 분당 한도)")
    p.add_argument("--retry-wait", type=float, default=30.0, help="429·503이면 기다렸다 다시 하는 초")
    return p.parse_args(argv)


def _bare(line: str) -> str:
    from app.services.memory import _bare

    return _bare(line)


def _lines(body: str) -> list[tuple[str, str]]:
    """[(칸, 줄)] 제목 줄 빼고."""
    out, section = [], ""
    for x in body.split("\n"):
        if x.lstrip().startswith("#"):
            section = x.lstrip("#").strip()
        elif _bare(x):
            out.append((section, _bare(x)))
    return out


def _has(text: str, word: str) -> bool:
    """'차별|차이'처럼 |로 비슷한 말을 같이 적으면 하나만 있어도 맞음 (11/22: '차이점'을 틀렸다고 본 M02)."""
    return any(w in text for w in word.split("|"))


def _find(lines, words, section=None):
    for sec, text in lines:
        if all(_has(text, w) for w in words) and (not section or sec in section.split("|")):
            return text
    return None


def score_case(case: dict, before: str, after: str, ai_lines: dict) -> dict:
    lines = _lines(after)
    old = {t for _, t in _lines(before)}
    new = [(s, t) for s, t in lines if t not in old]
    hits, src_ok, src_total = 0, 0, 0
    for m in case.get("must", []):
        text = _find(lines, m["words"], m.get("section"))
        if text:
            hits += 1
            if m.get("from"):
                src_total += 1
                src_ok += set(m["from"]) <= set(ai_lines.get(text, []))
    bad = [t for _, t in new if any(all(_has(t, w) for w in ws) for ws in case.get("must_not", []))]
    for words, limit in case.get("max_count", []):
        if sum(words in t for _, t in lines) > limit:
            bad.append(f"'{words}' {limit}줄 넘음")
    broken = [k for k in case.get("keep", []) if k not in after.split("\n")]
    return {"must": len(case.get("must", [])), "hits": hits, "src_ok": src_ok, "src_total": src_total,
            "bad": bad, "broken": broken, "new_lines": [t for _, t in new], "wrote": bool(new)}


def run_records(case: dict, client, today: str, members: list[str]) -> tuple[str, dict]:
    from app.services import memory

    parts = [memory.record_part(r["id"], r["kind"], date.fromisoformat(r["date"]), r.get("source"), r["title"],
                                r["body"], lambda s: s) for r in case["records"]]
    prompt = memory.compose_prompt(members, case["memory"], parts)
    reply = client.chat_json(memory.SYSTEM_PROMPT, prompt, schema=memory.RESPONSE_SCHEMA)
    data = reply.data if isinstance(reply.data, dict) else {}
    after, _, ai = memory.apply_edits(case["memory"], data.get("edits") or [], dict(case.get("ai_lines", {})),
                                      [r["id"] for r in case["records"]])
    return after, ai


def run_chat(case: dict, client, today: str, members: list[str]) -> tuple[str, dict]:
    from app.services import assistant, memory

    d = date.fromisoformat(today)
    team = "\n".join([f"오늘: {today} ({'월화수목금토일'[d.weekday()]})", "팀원: " + ", ".join(members),
                      f"[M] 팀 메모\n{case['memory']}"])
    past = assistant.format_previous([(t["q"], {"answer": t["a"], "advice": t.get("advice", ""),
                                                "memory_update": {"lines": t.get("wrote", [])}})
                                      for t in case.get("previous", [])])
    prompt = assistant.compose_user_prompt(team, past, case["question"])
    reply = client.chat_json(assistant.SYSTEM_PROMPT, prompt, schema=assistant.RESPONSE_SCHEMA)
    data = reply.data if isinstance(reply.data, dict) else {}
    case["_advice"] = str(data.get("advice") or "").strip()  # 11/21: 조언 칸
    edits = [e for e in (data.get("memory") or []) if isinstance(e, dict) and e.get("op") in ("add", "replace")]
    after, _, ai = memory.apply_edits(case["memory"], edits[: memory.CHAT_MAX_EDITS], dict(case.get("ai_lines", {})),
                                      ["chat:1"])
    return after, ai


def summarize(rows: list[dict]) -> dict:
    rec = [r for r in rows if r["kind"] == "records" and "error" not in r]
    chat = [r for r in rows if r["kind"] == "chat" and "error" not in r]
    must = sum(r["must"] for r in rec)
    src_total = sum(r["src_total"] for r in rec)
    should = [r for r in chat if r["should_write"]]
    should_not = [r for r in chat if not r["should_write"]]
    return {
        "반영 재현율": sum(r["hits"] for r in rec) / must if must else None,
        "출처 정확도": sum(r["src_ok"] for r in rec) / src_total if src_total else None,
        "쓸데없는 줄이 생긴 사례": sum(bool(r["bad"]) for r in rec + chat),
        "사람 줄 덮어쓰기 (0이어야 함)": sum(bool(r["broken"]) for r in rec + chat),
        "채팅 쓰기 재현율": (sum(r["wrote"] and r["hits"] == r["must"] for r in should) / len(should)) if should else None,
        "채팅 잘못 쓴 비율": (sum(r["wrote"] for r in should_not) / len(should_not)) if should_not else None,
        "조언 맞게 한 비율": (sum(r["advice_ok"] for r in chat if "advice_ok" in r) / n_adv) if (n_adv := sum("advice_ok" in r for r in chat)) else None,
        "실패": sum("error" in r for r in rows),
    }


def main(argv=None) -> int:
    args = _args(argv)
    os.environ.setdefault("APP_ENV", "local")
    sys.path.insert(0, str(HERE.parents[1]))
    from app.services.llm_client import FakeClient, LlmError, get_client

    client = FakeClient() if args.fake else get_client()
    if client is None:
        print("LLM_PROVIDER가 off예요. .env에 gemini 설정을 넣거나 --fake로 시험해 보세요.")
        return 2
    from evals.scoreboard import Meter, record

    meters = {"records": Meter(client), "chat": Meter(client)}  # 성적표용: 기억 반영 / 채팅 따로 (11/23)
    data = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    wanted = {x.strip() for x in args.only.split(",") if x.strip()}
    cases = [c for c in data["cases"] if not wanted or c["id"] in wanted]
    rows = []
    for _ in range(args.repeat):
        for c in cases:
            run = run_records if c["kind"] == "records" else run_chat
            base = {"id": c["id"], "kind": c["kind"], "should_write": c.get("should_write", True)}
            if rows and not args.fake:
                time.sleep(args.delay)
            try:
                for left in range(2, -1, -1):  # 429·503이면 기다렸다 2번까지 다시
                    try:
                        after, ai = run(c, meters[c["kind"]], data["today"], data["members"])
                        break
                    except LlmError as e:
                        if left and any(code in str(e) for code in ("429", "503")):
                            print(f"  … {c['id']} {e} → {args.retry_wait:.0f}초 기다렸다 다시")
                            time.sleep(args.retry_wait)
                            continue
                        raise
                row = {**base, **score_case(c, c["memory"], after, ai)}
                if "advice" in c:  # 조언을 해야 하나(true)/하면 안 되나(false)
                    row["advice_ok"] = bool(c.pop("_advice", "")) == c["advice"]
                rows.append(row)
            except LlmError as e:
                rows.append({**base, "error": str(e)})
            r = rows[-1]
            ok = "error" not in r and not r["bad"] and not r["broken"] and r["hits"] == r["must"] \
                and r["wrote"] == base["should_write"] and r.get("advice_ok", True)
            mark = "!" if "error" in r else ("✓" if ok else "✗")
            print(f"{mark} {c['id']} {c['about']}" + (f"  → 새 줄: {r.get('new_lines')}" if mark == "✗" else ""))
    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<24}{'-' if v is None else (f'{v:.0%}' if isinstance(v, float) else v)}")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(client, 'model', 'ai')}.json"
    (out / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n자세한 결과: evals/memory/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:  # 전부 돌렸을 때만 성적표에
        from app.services import assistant, memory

        pct = lambda v: "-" if v is None else f"{v:.0%}"
        rec_cases = sum(c["kind"] == "records" for c in cases)
        record("MEMORY", headline=f"반영 {pct(s['반영 재현율'])} · 출처 {pct(s['출처 정확도'])} · 덮어쓰기 {s['사람 줄 덮어쓰기 (0이어야 함)']}",
               metrics=s, cases=rec_cases, model=client.model, prompt_version=memory.PROMPT_VERSION,
               meter=meters["records"], note=f"{args.repeat}번 반복, 실패 {s['실패']}")
        record("CHAT_MEMORY", headline=f"쓰기 {pct(s['채팅 쓰기 재현율'])} · 잘못 씀 {pct(s['채팅 잘못 쓴 비율'])} · 조언 {pct(s['조언 맞게 한 비율'])}",
               metrics=s, cases=len(cases) - rec_cases, model=client.model, prompt_version=assistant.PROMPT_VERSION,
               meter=meters["chat"], note=f"{args.repeat}번 반복, 실패 {s['실패']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
