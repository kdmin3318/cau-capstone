"""AI 완료 조건 판정 프롬프트 실험.

시험 문제(scenarios.json)를 프롬프트 하나로 전부 돌려서, 사람 정답과 얼마나 맞는지 잽니다.
서비스와 같은 방식으로 판정합니다: PPT·Word는 실제 파일로 만들어 글을 뽑고, AI가 인용한 문장이
원문에 없으면 '판단 불가'로 바꿉니다. 결과는 evals/results/에 자세히, evals/experiment-log.md에 한 줄로 남습니다.

    cd backend
    python -m evals.run_eval                                   # 지금 서비스 프롬프트 (v1.1)
    python -m evals.run_eval --prompt evals/prompts/v2-draft.txt --runs 3
    python -m evals.run_eval --only S02,S05 --runs 1           # 몇 문제만
    python -m evals.run_eval --provider fake                   # 키 없이 스크립트만 시험

실제 AI는 .env의 LLM_PROVIDER, LLM_API_KEY, LLM_MODEL을 씁니다 (예: gemini).
"""

import argparse
import io
import json
import os
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def _parse_args(argv=None):
    p = argparse.ArgumentParser(description="AI 완료 조건 판정 프롬프트 실험")
    p.add_argument("--prompt", default="current", help="프롬프트 파일 경로. current면 서비스의 지금 프롬프트")
    p.add_argument("--label", default=None, help="기록에 남길 이름. 비우면 프롬프트 파일 이름")
    p.add_argument("--runs", type=int, default=1, help="같은 문제를 몇 번 돌릴지 (일관성 확인용, 3 추천)")
    p.add_argument("--only", default="", help="이 문제만 (쉼표로). 예: S02,S05")
    p.add_argument("--delay", type=float, default=4.0, help="호출 사이 쉬는 초 (무료 요금제 분당 한도 대비)")
    p.add_argument("--provider", default=None, help="이번만 다른 제공사로 (예: fake). 비우면 .env 설정")
    p.add_argument("--model", default=None, help="이번만 다른 모델로 (예: gemini-3.5-flash). 비우면 .env의 LLM_MODEL")
    p.add_argument("--timeout", type=int, default=None, help="이번만 응답 대기 초 (긴 문서·느린 모델용). 비우면 .env 설정")
    p.add_argument("--checklist", action="store_true",
                   help="답 형식에 'checked'(확인한 항목 목록)를 verdict보다 먼저 넣게 함 (Gemini만, 서비스 코드는 그대로)")
    p.add_argument("--scenarios", default=str(EVAL_DIR / "scenarios.json"))
    p.add_argument("--no-log", action="store_true", help="experiment-log.md에 기록하지 않음")
    return p.parse_args(argv)


@dataclass
class _File:
    """서비스의 Attachment 대신 쓰는 가벼운 모양 (ai_check.compose_content가 읽는 칸만)."""

    original_name: str
    extracted_text: str | None
    extract_status: str
    kind: str = "FILE"


def _make_file(spec: dict) -> _File:
    from app.services import file_text

    name = spec["name"]
    ext = os.path.splitext(name)[1].lower()
    if "slides" in spec:
        from pptx import Presentation

        prs = Presentation()
        for i, (title, body) in enumerate(spec["slides"]):
            s = prs.slides.add_slide(prs.slide_layouts[1])
            s.shapes.title.text = title
            s.placeholders[1].text = body
            if i == 0 and spec.get("notes_first_only"):
                s.notes_slide.notes_text_frame.text = spec["notes_first_only"]
        buf = io.BytesIO()
        prs.save(buf)
    elif "paragraphs" in spec:
        from docx import Document

        doc = Document()
        for para in spec["paragraphs"]:
            doc.add_paragraph(para)
        buf = io.BytesIO()
        doc.save(buf)
    elif "path" in spec:
        # 실제 파일 그대로 (실전 문제 R*): evals/ 기준 경로. 확장자는 path에서 읽음
        path = EVAL_DIR / spec["path"]
        ext = path.suffix.lower()
        buf = io.BytesIO(path.read_bytes())
    else:
        buf = io.BytesIO(spec["text"].encode("utf-8"))
    out = file_text.extract(ext, buf.getvalue())
    return _File(name, out.text, out.status)


def redact_names() -> list[str]:
    """서비스는 DB의 팀원 이름을 가림. 실험 도구는 .env의 EVAL_REDACT_NAMES(쉼표로)에서 읽음 (이름을 레포에 안 남기려고)."""
    raw = os.environ.get("EVAL_REDACT_NAMES", "")
    if not raw:
        try:
            from app.core.config import BACKEND_DIR

            for path in (BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"):
                if path.exists():
                    for line in path.read_text(encoding="utf-8").splitlines():
                        if line.startswith("EVAL_REDACT_NAMES="):
                            raw = line.split("=", 1)[1].strip().strip('"')
        except Exception:
            raw = ""
    # 긴 이름 먼저 (김동민을 먼저 가려야 '동민'만 남지 않음)
    return sorted({n.strip() for n in raw.split(",") if n.strip()}, key=len, reverse=True)


def build_content(sc: dict) -> str:
    """서비스와 같게: 본문 + 첨부 파일 글을 묶고, AI에 보내기 전에 이름·이메일·전화번호·학번을 가림."""
    from app.services.ai_check import compose_content, redact

    content = compose_content(sc.get("content", ""), [_make_file(f) for f in sc.get("files", [])])
    return redact(content, redact_names())[0]


TRANSIENT_MARKERS = ("HTTP 503", "HTTP 429", "HTTP 500", "HTTP 502", "HTTP 504", "Timeout")
RETRY_WAITS = (5, 15, 30)  # 서버 과부하(503)·분당 한도(429)는 잠깐 기다리면 대부분 풀림


def is_transient(message: str) -> bool:
    """잠깐 뒤 다시 하면 되는 오류인지 (프롬프트 탓이 아닌 오류)."""
    return any(m in message for m in TRANSIENT_MARKERS)


def judge_once(client, system: str, criteria: list[str], content: str, *, sleep=time.sleep) -> dict:
    """서비스(run_evaluation)와 같은 규칙으로 한 번 판정. 일시 오류는 기다렸다 다시 시도."""
    from app.services.ai_check import _parse_items, build_user_prompt, quote_in_text
    from app.services.llm_client import LlmError

    started = time.monotonic()
    retries = 0
    while True:
        try:
            reply = client.complete_json(
                system, build_user_prompt(criteria, content), criteria=criteria, content=content
            )
            items = _parse_items(reply.data, criteria)
            break
        except LlmError as e:
            if is_transient(str(e)) and retries < len(RETRY_WAITS):
                sleep(RETRY_WAITS[retries])
                retries += 1
                continue
            return {"error": str(e), "retries": retries, "seconds": round(time.monotonic() - started, 2)}
    out = []
    for it in items:
        verdict = it["verdict"]
        verified = verdict == "MET" and quote_in_text(it["quote"], content)
        downgraded = verdict == "MET" and not verified
        out.append(
            {
                "raw": verdict,
                "verdict": "UNDETERMINED" if downgraded else verdict,
                "quote": it["quote"],
                "quote_verified": verified,
                "quote_downgraded": downgraded,
                "feedback": it["feedback"],
            }
        )
    return {"items": out, "retries": retries, "seconds": round(time.monotonic() - started, 2)}


def summarize(scenarios: list[dict], runs: list[list[dict]]) -> dict:
    """runs[r][s] = 문제 s의 r번째 결과."""
    # 호출 실패(서버 과부하 등)는 프롬프트 실력과 무관하므로 일치도 계산에서 빼고 따로 센다.
    total = correct = sc_total = sc_correct = errors = failed_items = downgraded = retries = 0
    by_cat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    confusion: Counter = Counter()
    wrong: list[dict] = []
    stable = stable_total = 0
    seconds: list[float] = []
    for s_idx, sc in enumerate(scenarios):
        per_item_verdicts: list[set] = [set() for _ in sc["criteria"]]
        for r in runs:
            res = r[s_idx]
            seconds.append(res["seconds"])
            retries += res.get("retries", 0)
            if "error" in res:
                errors += 1
                failed_items += len(sc["criteria"])
                wrong.append({"id": sc["id"], "item": None, "expected": None, "got": "ERROR", "detail": res["error"]})
                continue
            sc_total += 1
            all_ok = True
            for i, (exp, got) in enumerate(zip(sc["expected"], res["items"], strict=True)):
                total += 1
                by_cat[sc["category"]][1] += 1
                confusion[(exp, got["verdict"])] += 1
                per_item_verdicts[i].add(got["verdict"])
                downgraded += got["quote_downgraded"]
                if got["verdict"] == exp:
                    correct += 1
                    by_cat[sc["category"]][0] += 1
                else:
                    all_ok = False
                    wrong.append(
                        {
                            "id": sc["id"],
                            "item": i,
                            "criterion": sc["criteria"][i],
                            "expected": exp,
                            "got": got["verdict"],
                            "raw": got["raw"],
                            "quote": got["quote"],
                            "feedback": got["feedback"],
                        }
                    )
            sc_correct += all_ok
        for v in per_item_verdicts:
            stable_total += 1
            stable += len(v) <= 1
    def rate(exp: str, got: str) -> float:
        n = sum(v for (e, _), v in confusion.items() if e == exp)
        return round(confusion[(exp, got)] / n, 4) if n else 0

    return {
        "item_accuracy": round(correct / total, 4) if total else 0,
        # 억울한 미충족: 사람은 충족인데 AI가 미충족 (가장 해로움, 목표 5% 이하) / 놓친 미충족: 사람은 미충족인데 AI가 충족
        "unfair_not_met": rate("MET", "NOT_MET"),
        "missed_not_met": rate("NOT_MET", "MET"),
        "scenario_accuracy": round(sc_correct / sc_total, 4) if sc_total else 0,
        "consistency": round(stable / stable_total, 4) if stable_total else 0,
        "judged_items": total,
        "errors": errors,
        "failed_items": failed_items,
        "failure_rate": round(errors / (errors + sc_total), 4) if errors + sc_total else 0,
        "retries": retries,
        "quote_downgraded": downgraded,
        "avg_seconds": round(sum(seconds) / len(seconds), 2) if seconds else 0,
        "by_category": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_cat.items())},
        "confusion": {f"{e}→{g}": n for (e, g), n in sorted(confusion.items())},
        "wrong": wrong,
    }


LOG_HEADER = (
    "# AI 판정 프롬프트 실험 기록\n\n"
    "`python -m evals.run_eval`을 돌릴 때마다 한 줄씩 자동으로 쌓입니다. 바꾼 점·생각은 직접 적어 두세요.\n\n"
    "| 날짜 | 프롬프트 | 모델 | 문제×반복 | 항목 일치도 | 문제 단위 정답률 | 일관성 | 실패 | 틀린 문제 | 바꾼 점·메모 |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)


def append_log(path: Path, row: dict) -> None:
    if not path.exists():
        path.write_text(LOG_HEADER, encoding="utf-8")
    wrong_ids = sorted({w["id"] for w in row["summary"]["wrong"] if w["got"] != "ERROR"})
    s = row["summary"]
    line = (
        f"| {row['started_at'][:16].replace('T', ' ')} | {row['label']} | {row['model']} | "
        f"{row['n_scenarios']}×{row['runs']} | {s['item_accuracy']:.0%} | {s['scenario_accuracy']:.0%} | "
        f"{s['consistency']:.0%} | {s['errors']} | {', '.join(wrong_ids) or '-'} |  |\n"
    )
    with path.open("a", encoding="utf-8") as f:
        f.write(line)


def _use_checklist_schema() -> None:
    """실험용: 조건마다 '확인한 항목'을 판정보다 먼저 쓰게 하는 응답 형식으로 바꿈.
    '마다'·'모든' 조건을 말(규칙)로 시키는 대신 형식으로 하나씩 적게 만드는 시도. 서비스는 _parse_items가 이 칸을 무시함."""
    import copy

    from app.services import llm_client

    schema = copy.deepcopy(llm_client.GEMINI_RESPONSE_SCHEMA)
    item = schema["properties"]["items"]["items"]
    item["properties"]["checked"] = {
        "type": "ARRAY",
        "description": "조건이 가리키는 대상을 하나씩. '마다'·'모든'이면 해당하는 것을 전부 적고 각각 있는지 표시",
        "items": {
            "type": "OBJECT",
            "properties": {"what": {"type": "STRING"}, "found": {"type": "BOOLEAN"}},
            "required": ["what", "found"],
        },
    }
    item["required"] = ["index", "checked", "verdict", "quote", "feedback"]
    item["propertyOrdering"] = ["index", "checked", "verdict", "quote", "feedback"]
    llm_client.GEMINI_RESPONSE_SCHEMA = schema


def main(argv=None) -> int:
    args = _parse_args(argv)
    os.environ.setdefault("APP_ENV", "local")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    from app.core.config import get_settings
    from app.services import ai_check
    from app.services.llm_client import FakeClient, get_client

    if args.provider == "fake":
        client = FakeClient()
    else:
        if args.provider:
            os.environ["LLM_PROVIDER"] = args.provider
        if args.model:
            os.environ["LLM_MODEL"] = args.model
        if args.timeout:
            os.environ["LLM_TIMEOUT_SECONDS"] = str(args.timeout)
        if args.provider or args.model or args.timeout:
            get_settings.cache_clear()
        if args.checklist:
            _use_checklist_schema()
        client = get_client()
    if client is None:
        print("LLM_PROVIDER가 off예요. .env에 gemini 설정을 넣거나 --provider fake로 시험해 보세요.")
        return 2
    from evals.scoreboard import Meter, record

    client = Meter(client)  # 성적표용 호출 시간·토큰 (11/23)

    if args.prompt == "current":
        system, label = ai_check.SYSTEM_PROMPT, args.label or f"current-{ai_check.PROMPT_VERSION}"
    else:
        system = Path(args.prompt).read_text(encoding="utf-8").strip()
        label = args.label or Path(args.prompt).stem

    data = json.loads(Path(args.scenarios).read_text(encoding="utf-8"))
    scenarios = data["scenarios"]
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        scenarios = [s for s in scenarios if s["id"] in wanted]
    drafts = sum(s.get("label_status") != "reviewed" for s in scenarios)

    started = datetime.now()
    print(f"프롬프트 {label} · 모델 {client.model} · 문제 {len(scenarios)}개 × {args.runs}번")
    contents = {s["id"]: build_content(s) for s in scenarios}
    runs: list[list[dict]] = []
    for r in range(args.runs):
        results = []
        for sc in scenarios:
            res = judge_once(client, system, sc["criteria"], contents[sc["id"]])
            mark = "!" if "error" in res else "".join(
                "." if got["verdict"] == exp else "x" for exp, got in zip(sc["expected"], res["items"], strict=True)
            )
            print(f"  [{r + 1}/{args.runs}] {sc['id']} {mark}")
            results.append(res)
            if args.delay and client.model != "fake-keyword-v1":
                time.sleep(args.delay)
        runs.append(results)

    summary = summarize(scenarios, runs)
    out_dir = EVAL_DIR / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = started.strftime("%Y%m%d-%H%M%S")
    row = {
        "started_at": started.isoformat(timespec="seconds"),
        "label": label,
        "model": client.model,
        "runs": args.runs,
        "n_scenarios": len(scenarios),
        "draft_labels": drafts,
        "system_prompt": system,
        "summary": summary,
        "details": [
            {"id": sc["id"], "expected": sc["expected"], "runs": [runs[r][i] for r in range(args.runs)]}
            for i, sc in enumerate(scenarios)
        ],
    }
    result_path = out_dir / f"{stamp}_{label.replace('/', '_')}.json"
    result_path.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.no_log:
        append_log(EVAL_DIR / "experiment-log.md", row)
        if args.prompt == "current" and not args.only and summary.get("failure_rate", 0) > 0.2:
            print(f"호출 실패가 {summary['errors']}번이라 성적표에 안 남겼어요 (20% 넘으면 숫자를 믿기 어려움).")
        elif args.prompt == "current" and not args.only:  # 서비스 프롬프트로 전부 돌렸을 때만 성적표에
            record("JUDGE", headline=f"항목 일치도 {summary['item_accuracy']:.0%}",
                   metrics={k: summary.get(k) for k in ("item_accuracy", "scenario_accuracy", "unfair_not_met",
                                                         "missed_not_met", "consistency", "errors")},
                   cases=len(scenarios), model=client.model, prompt_version=ai_check.PROMPT_VERSION, meter=client,
                   note=f"{args.runs}번 반복, 실패 {summary['errors']}번은 점수에서 뺌")

    print()
    print(
        f"항목 일치도      {summary['item_accuracy']:.0%}   (목표 80%, PRD 3장 · 답을 받은 {summary['judged_items']}개 항목 기준)"
    )
    print(f"문제 단위 정답률 {summary['scenario_accuracy']:.0%}")
    print(f"억울한 미충족    {summary['unfair_not_met']:.0%}   (사람은 충족인데 AI가 미충족, 목표 5% 이하)")
    print(f"놓친 미충족      {summary['missed_not_met']:.0%}   (사람은 미충족인데 AI가 충족, 목표 10% 이하)")
    print(f"일관성           {summary['consistency']:.0%}   (같은 문제를 여러 번 돌려 결과가 같은 비율)")
    print(
        f"호출 실패        {summary['errors']}번 ({summary['failure_rate']:.0%}, 일치도 계산에서 뺌) · "
        f"자동 재시도 {summary['retries']}번"
    )
    print(f"인용 검증        판단 불가로 바뀐 항목 {summary['quote_downgraded']}개")
    print(f"평균 응답        {summary['avg_seconds']}초")
    print(f"유형별           {summary['by_category']}")
    if summary["wrong"]:
        print("\n틀린 항목")
        for w in summary["wrong"]:
            if w["got"] == "ERROR":
                print(f"  {w['id']}  실패: {w['detail']}")
            else:
                why = w["feedback"] or w["quote"] or ""
                print(f"  {w['id']}-{w['item']} 「{w['criterion']}」 정답 {w['expected']} / AI {w['got']}  {why[:80]}")
    if drafts:
        print(f"\n※ 사람 정답이 아직 draft인 문제 {drafts}개: scenarios.json의 expected를 팀원이 확인하고 reviewed로 바꿔 주세요.")
    print(f"\n자세한 결과: {result_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
