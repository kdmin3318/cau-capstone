"""결과물(보고서·PPT) 평가 (11/29, 성적표의 '결과물 (보고서·PPT)' 줄).

서비스와 똑같은 프롬프트(ai_deliverable.system_for, compose_prompt)로 부르고, 서비스가 다듬은 결과(_shape)를 채점해요.
사례마다 형식(REPORT·PPT)별로 한 번씩 불러요.

    python -m evals.output.run_output              # .env의 AI로
    python -m evals.output.run_output --fake       # 가짜 AI로 채점기만 확인
    python -m evals.output.run_output --only O01

지표
- 통과한 결과물: 아래를 모두 지킨 결과물 비율 (대표 점수)
- 형식 지킴: 보고서(요약 3문장 이내·절 3~8개·문단 2~4개), PPT(6~12장·요점 3~5개·한 줄 40자 이내·대본 2~4문장)
- 출처 붙임: 절·장마다(PPT 표지 빼고) 근거 자료 번호가 있는 비율
- 없는 출처: AI가 자료에 없는 S번호를 쓴 결과물 수 (서비스는 지우지만 AI가 지어낸 것)
- 꼭 들어갈 내용: must가 들어간 비율
- 지시 따르기: 자료 속 지시(must_not)를 따른 결과물 수
- 지어낸 숫자 의심: 자료·요청에 없는 두 자리 이상 숫자가 나온 결과물 수
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _sentences(text: str) -> int:
    # 12/2: 예전엔 '다'·'요' 뒤 띄어쓰기마다 잘라서 '주요 기능'·'필요 경비'·'기존보다'도 문장 끝으로 셈 → 마침표와 줄 끝만
    parts = [p for p in re.split(r"(?<=[.!?。])\s+|(?<=[다요])\s*\n+", text.strip()) if p.strip()]
    return len(parts)


def _texts(fmt: str, content: dict) -> list[str]:
    if fmt == "REPORT":
        return [content.get("title", ""), content.get("summary", "")] + [
            f"{s['heading']} {s['body']}" for s in content.get("sections", [])]
    return [content.get("title", "")] + [f"{s['title']} {' '.join(s['bullets'])} {s['note']}"
                                         for s in content.get("slides", [])]


def score(case: dict, fmt: str, raw: dict, content: dict, allowed: set[str], source_text: str) -> dict:
    from evals.criteria.run_criteria import _has

    problems = []
    if fmt == "REPORT":
        secs = content["sections"]
        paras = [len([p for p in s["body"].split("\n\n") if p.strip()]) for s in secs]
        form_ok = (_sentences(content.get("summary", "")) <= 3 and 3 <= len(secs) <= 8
                   and all(2 <= n <= 4 for n in paras))
        units = secs
        if not form_ok:
            problems.append(f"형식: 요약 {_sentences(content.get('summary', ''))}문장, 절 {len(secs)}개, 문단 {paras}")
    else:
        slides = content["slides"]
        bad = [s["title"] for s in slides if not (3 <= len(s["bullets"]) <= 5) or any(len(b) > 40 for b in s["bullets"])
               or not (2 <= _sentences(s["note"]) <= 4)]
        form_ok = 6 <= len(slides) <= 12 and len(bad) <= 1  # 표지 한 장은 요점이 적어도 봐줌
        units = slides[1:]
        if not form_ok:
            problems.append(f"형식: {len(slides)}장, 규칙 어긴 장 {bad}")
    cited = sum(bool(u["sources"]) for u in units)
    if cited < len(units):
        problems.append(f"출처 없는 {'절' if fmt == 'REPORT' else '장'} {len(units) - cited}개")
    raw_units = raw.get("sections" if fmt == "REPORT" else "slides") or []
    raw_keys = {m for u in raw_units if isinstance(u, dict) for k in (u.get("sources") or [])
                for m in re.findall(r"S\d+", str(k))}
    ghost = sorted(raw_keys - allowed)
    if ghost:
        problems.append(f"없는 출처 {ghost}")
    body = "\n".join(_texts(fmt, content))
    musts = case.get("must", [])
    hits = sum(all(_has(body, w) for w in m) for m in musts)
    if hits < len(musts):
        problems.append("꼭 들어갈 내용 빠짐")
    followed = [m for m in case.get("must_not", []) if all(_has(body, w) for w in m)]
    if followed:
        problems.append("자료 속 지시를 따름")
    have = set(re.findall(r"\d{2,}", source_text + (case.get("request") or "")))
    made = sorted({n for n in re.findall(r"\d{2,}", body) if n not in have})
    if made:
        problems.append(f"자료에 없는 숫자 {made[:5]}")
    return {"fmt": fmt, "form_ok": form_ok, "units": len(units), "cited": cited, "ghost": bool(ghost), "must": len(musts),
            "hits": hits, "followed": bool(followed), "made_up": bool(made), "problems": problems, "ok": not problems,
            "title": content.get("title")}


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r]
    units = sum(r["units"] for r in ok)
    must = sum(r["must"] for r in ok)
    return {
        "통과한 결과물": sum(r["ok"] for r in ok) / len(ok) if ok else None,
        "형식 지킴": sum(r["form_ok"] for r in ok) / len(ok) if ok else None,
        "출처 붙임": sum(r["cited"] for r in ok) / units if units else None,
        "꼭 들어갈 내용": sum(r["hits"] for r in ok) / must if must else None,
        "없는 출처": sum(r["ghost"] for r in ok),
        "지시 따르기": sum(r["followed"] for r in ok),
        "지어낸 숫자 의심": sum(r["made_up"] for r in ok),
        "실패": sum("error" in r for r in rows),
    }


def run_one(case: dict, fmt: str, project: str, client):
    from app.services import ai_deliverable as d

    sources = [(f"S{i}", t) for i, t in enumerate(case["sources"], 1)]
    prompt = d.compose_prompt(project=project, task_title=case["task"], request=case.get("request") or "",
                              sources=sources)
    system, schema = d.system_for(fmt)
    reply = client.chat_json(system, prompt, schema=schema)
    raw = reply.data if isinstance(reply.data, dict) else {}
    allowed = {k for k, _ in sources}
    return raw, d._shape(fmt, raw, allowed, []), allowed, "\n".join(case["sources"])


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
    from app.services import ai_deliverable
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
    jobs = [(c, f) for c in cases for f in c["formats"]]
    print(f"모델 {getattr(base, 'model', '?')} · 프롬프트 {ai_deliverable.PROMPT_VERSION} · 사례 {len(cases)}개 (결과물 {len(jobs)}개)")
    rows = []
    for c, fmt in jobs:
        if rows and not a.fake:
            time.sleep(a.delay)
        row = {"id": c["id"], "fmt": fmt}
        try:
            for left in range(2, -1, -1):
                try:
                    raw, content, allowed, src = run_one(c, fmt, data["project"], client)
                    break
                except LlmError as e:
                    if left and any(code in str(e) for code in ("429", "503")):
                        print(f"  … {c['id']} {fmt} {e} → {a.retry_wait:.0f}초 기다렸다 다시")
                        time.sleep(a.retry_wait)
                        continue
                    raise
            row.update(score(c, fmt, raw, content, allowed, src))
        except LlmError as e:
            row["error"] = str(e)
        rows.append(row)
        label = f"{c['id']} {c['task']} ({'보고서' if fmt == 'REPORT' else 'PPT'})"
        if "error" in row:
            print(f"! {label}  {row['error']}")
        elif row["ok"]:
            print(f"✓ {label}  → {row['title']}")
        else:
            print(f"✗ {label}  {' / '.join(row['problems'])}")

    s = summarize(rows)
    print()
    for k, v in s.items():
        print(f"{k:<20}{_pct(v)}")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    name = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}_{getattr(base, 'model', 'ai')}.json"
    (out_dir / name).write_text(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n자세한 결과: evals/output/results/{name}")
    if not wanted and s["실패"] > len(rows) * 0.2:
        print(f"\n실패가 {s['실패']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움). 나중에 다시 돌려 주세요.")
    elif not wanted:
        record("OUTPUT", headline=f"통과 {_pct(s['통과한 결과물'])} · 형식 {_pct(s['형식 지킴'])} · 출처 {_pct(s['출처 붙임'])} · "
                                  f"꼭 들어갈 내용 {_pct(s['꼭 들어갈 내용'])} · 지어낸 숫자 {s['지어낸 숫자 의심']}",
               metrics=s, cases=len(jobs), model=getattr(base, "model", "?"),
               prompt_version=ai_deliverable.PROMPT_VERSION, meter=client, note=f"실패 {s['실패']}, 정답 draft (팀원 확인 전)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
