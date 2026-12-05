"""AI 기능 성적표 (11/23 회의: 기능마다 지표·점수·프롬프트 버전·문제 수·평균 단가·응답 시간을 한 표로, 계속 쌓기).

평가를 돌릴 때마다 evals/scoreboard.jsonl에 한 줄씩 쌓이고(이 파일은 git에 올려서 팀이 같이 봄),
아래 명령으로 노션 표와 같은 칸의 표가 나옵니다.

    python -m evals.scoreboard              # 기능마다 가장 최근 결과 표 (evals/scoreboard.md에도 저장)
    python -m evals.scoreboard --history    # 쌓인 기록 전부 (점수가 어떻게 바뀌었나)
    python -m evals.scoreboard --db         # 평가셋이 없는 기능도 실제 사용 기록(ai_calls)의 평균 단가·응답 시간으로 채움

평균 단가: .env의 LLM_PRICE_INPUT_PER_MTOK·LLM_PRICE_OUTPUT_PER_MTOK(100만 토큰당 달러)가 있으면 달러, 없으면 토큰 수만.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
LOG = EVAL_DIR / "scoreboard.jsonl"
OUT = EVAL_DIR / "scoreboard.md"


# ---------- 기능 목록 (표의 줄) ----------

def _versions() -> dict[str, str]:
    from app.services import (
        ai_check,
        ai_deliverable,
        assistant,
        criteria_ai,
        memory,
        plan_ai,
        plan_revise,
    )

    return {"JUDGE": ai_check.PROMPT_VERSION, "CRITERIA": criteria_ai.PROMPT_VERSION, "PLAN": plan_ai.PROMPT_VERSION,
            "SPLIT": plan_ai.SPLIT_PROMPT_VERSION, "REVISE": plan_revise.PROMPT_VERSION, "MEMORY": memory.PROMPT_VERSION,
            "ASK": assistant.PROMPT_VERSION, "CHAT_MEMORY": assistant.PROMPT_VERSION, "OUTPUT": ai_deliverable.PROMPT_VERSION}


def _count(path: str, key: str | None = None, kind: str | None = None) -> int:
    p = EVAL_DIR / path
    if not p.exists():
        return 0
    data = json.loads(p.read_text(encoding="utf-8"))
    items = data[key] if key else data
    return sum(1 for x in items if kind is None or x.get("kind") == kind)


def _count_outputs() -> int:
    """결과물 평가는 사례마다 형식(보고서·PPT)별로 하나씩이라 결과물 수로 셈."""
    p = EVAL_DIR / "output/cases.json"
    return sum(len(c["formats"]) for c in json.loads(p.read_text(encoding="utf-8"))["cases"]) if p.exists() else 0


# (표 이름, 평가 기록 이름, ai_calls feature, 평가셋 개수, 지표 설명)
ROWS = [
    ("마감 판정", "JUDGE", "JUDGE", lambda: _count("scenarios.json", "scenarios"),
     "항목 일치도: 완료 조건마다 AI 판정(충족·미충족·판단 불가)이 사람 정답과 같은 비율"),
    ("완료 조건 추천·점검", "CRITERIA", "CRITERIA", lambda: _count("criteria/cases.json", "cases"),
     "점검 정확도(확인 가능/어려움이 사람 정답과 같은 비율) · 추천 규칙 지킴 · 꼭 있어야 할 조건"),
    ("첫 계획 초안", "PLAN", "PLAN", lambda: _count("plan/cases.json", "cases"),
     "통과한 사례(아래 모두 지킴) · 단계 규칙 · 작업 날짜(오늘~마감·1~7일·단계 안) · 완료 조건 규칙"),
    ("작업 쪼개기", "SPLIT", "SPLIT", lambda: _count("split/cases.json", "cases"),
     "통과한 사례(아래 모두 지킴) · 꼭 있어야 할 작업 · 날짜(단계 안·1~7일) · 완료 조건 규칙"),
    ("계획 수정", "REVISE", "REVISE", lambda: _count("revise/cases.json", "cases"),
     "통과한 사례(아래 모두 지킴) · 필요한 변경 찾음 · 바꿀 게 없을 때 그대로 · 하면 안 되는 변경(근거 없음·끝난 작업·지시 따르기)"),
    ("AI 팀원 기억 반영", "MEMORY", "MEMORY", lambda: _count("memory/cases.json", "cases", "records"),
     "반영 재현율(적어야 할 것을 맞는 칸에) · 출처 정확도 · 쓸데없는 줄 · 사람 줄 덮어쓰기"),
    ("채팅 답변", "ASK", "ASK", lambda: _count("qa/questions.json", "questions"),
     "정답률 · 근거 찾음 · 지어냄(자료에 없는 질문에 모른다고 했나)"),
    ("채팅 중 기억 쓰기·조언", "CHAT_MEMORY", None, lambda: _count("memory/cases.json", "cases", "chat"),
     "채팅 쓰기 재현율 · 잘못 쓴 비율 · 조언 맞게 한 비율"),
    ("결과물 (보고서·PPT)", "OUTPUT", "OUTPUT", lambda: _count_outputs(),
     "통과한 결과물(아래 모두 지킴) · 형식 · 출처 붙임 · 꼭 들어갈 내용 · 자료 속 지시 안 따름 · 지어낸 숫자 없음"),
]


# ---------- 평가 중에 호출마다 시간·토큰 재기 ----------

class Meter:
    """평가 스크립트의 AI 클라이언트를 감싸서 호출마다 걸린 시간과 토큰을 모음 (답은 그대로 돌려줌)."""

    def __init__(self, client):
        self._c = client
        self.calls: list[tuple[float, object]] = []

    def __getattr__(self, name):
        return getattr(self._c, name)

    def _timed(self, fn, *a, **kw):
        t = time.monotonic()
        reply = fn(*a, **kw)
        self.calls.append((time.monotonic() - t, getattr(reply, "usage", None)))
        return reply

    def chat_json(self, *a, **kw):
        return self._timed(self._c.chat_json, *a, **kw)

    def complete_json(self, *a, **kw):
        return self._timed(self._c.complete_json, *a, **kw)

    def summary(self) -> dict:
        from app.services.ai_log import cost_usd

        n = len(self.calls)
        if not n:
            return {"calls": 0}
        ins = [u.input_tokens for _, u in self.calls if u is not None and u.input_tokens is not None]
        outs = [(u.output_tokens or 0) + (u.thinking_tokens or 0) for _, u in self.calls
                if u is not None and u.input_tokens is not None]
        costs = [float(c) for _, u in self.calls if (c := cost_usd(u)) is not None]
        return {"calls": n, "avg_seconds": round(sum(s for s, _ in self.calls) / n, 2),
                "avg_input_tokens": round(sum(ins) / len(ins)) if ins else None,
                "avg_output_tokens": round(sum(outs) / len(outs)) if outs else None,
                "avg_cost_usd": round(sum(costs) / len(costs), 6) if costs else None}


def record(key: str, *, headline: str, metrics: dict, cases: int, model: str, prompt_version: str,
           meter: Meter | None = None, note: str = "", scorer: str = "") -> None:
    """평가 한 번의 결과를 scoreboard.jsonl에 한 줄 (가짜 AI로 돌린 건 안 남김)."""
    if "fake" in (model or ""):
        return
    row = {"at": datetime.now().astimezone().isoformat(timespec="minutes"), "key": key, "headline": headline,
           "metrics": metrics, "cases": cases, "model": model, "prompt_version": prompt_version,
           **(meter.summary() if meter else {}), "note": note, **({"scorer": scorer} if scorer else {})}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"성적표에 기록: evals/scoreboard.jsonl ({key}) → python -m evals.scoreboard 로 표 보기")


# ---------- 표 만들기 ----------

def _load() -> list[dict]:
    if not LOG.exists():
        return []
    return [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines() if x.strip()]


def _price(r: dict) -> str:
    if r.get("avg_cost_usd") is not None:
        return f"${r['avg_cost_usd']:.5f}/회"
    if r.get("avg_input_tokens") is not None:
        return f"입력 {r['avg_input_tokens']:,} · 출력 {r.get('avg_output_tokens') or 0:,} 토큰/회"
    return "-"


def _secs(r: dict) -> str:
    return f"{r['avg_seconds']:.1f}초" if r.get("avg_seconds") is not None else "-"


def _from_db(days: int) -> dict[str, dict]:
    """실제 사용 기록에서 기능별 평균 (성공한 호출만)."""
    from datetime import timedelta

    from sqlalchemy import func, select

    from app.core.time import now_utc
    from app.db.session import SessionLocal
    from app.models.ai_call import AiCall

    out = {}
    with SessionLocal() as db:
        rows = db.execute(select(
            AiCall.feature, func.count(), func.avg(AiCall.duration_ms), func.avg(AiCall.input_tokens),
            func.avg(func.coalesce(AiCall.output_tokens, 0) + func.coalesce(AiCall.thinking_tokens, 0)),
            func.avg(AiCall.cost_usd)).where(AiCall.status == "OK", AiCall.created_at >= now_utc() - timedelta(days=days))
            .group_by(AiCall.feature)).all()
    for f, n, ms, i, o, c in rows:
        out[f] = {"calls": n, "avg_seconds": float(ms) / 1000 if ms is not None else None,
                  "avg_input_tokens": round(float(i)) if i is not None else None,
                  "avg_output_tokens": round(float(o)) if o is not None else None,
                  "avg_cost_usd": float(c) if c is not None else None}
    return out


# ---------- 여러 번 돌려서 안정됐나 (11/27 동민: 한 번 점수 말고 안정될 때까지) ----------

# 기능마다 대표 점수 하나 (metrics 안의 이름)
PRIMARY = {"JUDGE": "item_accuracy", "CRITERIA": "점검 정확도", "SPLIT": "통과한 사례", "PLAN": "통과한 사례", "REVISE": "통과한 사례", "OUTPUT": "통과한 결과물", "ASK": "accuracy", "MEMORY": "반영 재현율", "CHAT_MEMORY": "채팅 쓰기 재현율"}
STABLE_RUNS = 3      # 같은 조건으로 최소 이만큼 돌려야 판단
STABLE_SPREAD = 0.05  # 최근 기록의 최고-최저가 5%p 이내면 '안정'
WINDOW = 5           # 최근 몇 번을 볼지
# 통과한 사례 비율이 대표 점수인 기능: 문제 하나가 몇 %p인지 (12/2: 결과물 14개면 하나가 7%p라 5%p 기준으론 똑같아야만 안정)
PASS_RATE = {"SPLIT", "PLAN", "REVISE", "OUTPUT"}


def _step(r: dict) -> float:
    """대표 점수가 움직이는 가장 작은 칸. 통과율이면 1/문제 수, 아니면 0."""
    if r["key"] not in PASS_RATE:
        return 0.0
    n = _count_outputs() if r["key"] == "OUTPUT" else r.get("cases") or 0
    return 1 / n if n else 0.0


def _score(r: dict) -> float | None:
    v = (r.get("metrics") or {}).get(PRIMARY.get(r["key"], ""))
    return float(v) if isinstance(v, int | float) else None


def stability(rows: list[dict], latest: dict) -> dict | None:
    """latest와 같은 조건(기능·프롬프트 버전·모델·문제 수)으로 돌린 최근 기록의 평균·범위·판정.

    조건이 하나라도 바뀌면(프롬프트 수정, 문제 추가) 처음부터 다시 셈: 다른 시험의 점수를 섞으면 안 되니까.
    """
    # scorer: 채점 방식을 고치면 바뀜 (12/2 작업 쪼개기 '겹침'을 제목만으로) → 예전 점수와 안 섞음
    same = [s for r in rows if (r["key"], r["prompt_version"], r["model"], r["cases"], r.get("scorer", ""))
            == (latest["key"], latest["prompt_version"], latest["model"], latest["cases"], latest.get("scorer", ""))
            and (s := _score(r)) is not None][-WINDOW:]
    if not same:
        return None
    n, lo, hi = len(same), min(same), max(same)
    if n < STABLE_RUNS:
        verdict = f"{STABLE_RUNS}번 이상 돌려야 판단"
    elif hi - lo <= max(STABLE_SPREAD, _step(latest)) + 1e-9:  # 5%p 또는 문제 하나 차이
        verdict = "안정"
    else:
        verdict = "흔들림"
    out = {"runs": n, "mean": sum(same) / n, "min": lo, "max": hi, "verdict": verdict, "perfect": lo >= 0.995}
    return out


def _stab_text(st: dict | None) -> str:
    if not st:
        return "-"
    s = f"{st['runs']}번 평균 {st['mean']:.0%}"
    if st["runs"] > 1:
        s += f" ({st['min']:.0%}~{st['max']:.0%})"
    s += f" · {st['verdict']}"
    if st["perfect"]:
        s += " · 계속 만점이라 문제를 더 어렵게"
    return s


def table(use_db: bool = False, days: int = 30) -> str:
    rows, versions = _load(), _versions()
    latest = {}
    for r in rows:
        latest[r["key"]] = r
    # 지금 서비스 프롬프트 버전으로 돌린 기록이 있으면 그걸 보여 줌 (11/29: 판정을 v1.4 → v1.2로 되돌렸는데 표엔 v1.4 점수가 나옴)
    for k in list(latest):
        same = [r for r in rows if r["key"] == k and r["prompt_version"] == versions.get(k)]
        if same:
            latest[k] = same[-1]
    real, db_note = {}, ""
    if use_db:
        try:
            real = _from_db(days)
        except Exception as e:  # noqa: BLE001  (DB가 안 켜져 있어도 표는 나오게)
            db_note = f"\n\n(실사용 기록을 못 읽었어요: {type(e).__name__}. DB가 켜져 있는지 확인하세요)"
    lines = [("| 무슨 AI 기능 | metric 어떻게 되는지랑 점수 | 프롬프트 버전 | 테스트 데이터셋 개수 | 평균 단가 | 응답 시간 "
              "| 여러 번 돌린 결과 |"),
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for name, key, feature, count, desc in ROWS:
        r = latest.get(key)
        now_v = versions.get(key, "-")
        if r:
            score = f"{r['headline']} ({r['at'][5:10].replace('-', '/')}) — {desc}"
            ver = now_v if r["prompt_version"] == now_v else f"{now_v} (점수는 {r['prompt_version']} 기준)"
        else:
            score, ver = desc, now_v
        price, secs = (_price(r), _secs(r)) if r else ("-", "-")
        if feature and feature in real and (price == "-" or secs == "-"):
            u = real[feature]
            price = price if price != "-" else _price(u) + f" (실사용 {u['calls']}회)"
            secs = secs if secs != "-" else _secs(u) + " (실사용)"
        n = count()
        stab = _stab_text(stability(rows, r)) if r else "-"
        lines.append(f"| {name} | {score} | {ver} | {n if n else '없음'} | {price} | {secs} | {stab} |")
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    return (f"# AI 기능 성적표\n\n{stamp} 기준. `python -m evals.scoreboard`로 다시 만들기"
            + (f" (평가셋 없는 기능의 단가·시간은 최근 {days}일 실제 사용 기록)" if use_db else "") + "\n\n"
            + "\n".join(lines) + db_note + "\n\n"
            + f"여러 번 돌린 결과: 프롬프트 버전·모델·문제 수가 같은 최근 {WINDOW}번의 대표 점수"
            + f" ({', '.join(f'{k} {v}' for k, v in PRIMARY.items())})."
            + f" {STABLE_RUNS}번 이상이고 최고-최저가 {STABLE_SPREAD:.0%}p 이내(통과율은 문제 하나 차이까지)면 '안정'."
            + " 프롬프트를 고치거나 문제를 추가하면 처음부터 다시 셈. `python -m evals.run_all`로 한 번에 돌리기\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--history", action="store_true", help="쌓인 기록 전부")
    p.add_argument("--db", action="store_true", help="실제 사용 기록(ai_calls)으로 단가·시간 채우기")
    p.add_argument("--days", type=int, default=30)
    a = p.parse_args(argv)
    os.environ.setdefault("APP_ENV", "local")
    sys.path.insert(0, str(EVAL_DIR.parent))
    if a.history:
        print("| 언제 | 기능 | 결과 | 프롬프트 | 문제 수 | 모델 | 평균 단가 | 응답 시간 | 메모 |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in _load():
            print(f"| {r['at'][:16].replace('T', ' ')} | {r['key']} | {r['headline']} | {r['prompt_version']} | {r['cases']} | "
                  f"{r['model']} | {_price(r)} | {_secs(r)} | {r.get('note', '')} |")
        return 0
    md = table(a.db, a.days)
    OUT.write_text(md, encoding="utf-8")
    print(md)
    print(f"저장: {OUT.relative_to(EVAL_DIR.parent)} (노션 표에 그대로 붙여 넣기)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
