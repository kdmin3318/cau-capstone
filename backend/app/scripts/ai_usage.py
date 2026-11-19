"""AI 호출 기록 요약: 기능·프롬프트 버전별 속도, 실패, 토큰, 비용.

    python -m app.scripts.ai_usage            # 최근 7일
    python -m app.scripts.ai_usage --days 30
    python -m app.scripts.ai_usage --team 3   # 한 팀만

가격 책정용: '평균 비용'은 호출 한 번 값, '팀·일 평균'은 AI를 쓴 팀이 하루에 쓰는 값.
비용은 .env의 LLM_PRICE_INPUT_PER_MTOK / LLM_PRICE_OUTPUT_PER_MTOK을 적어야 계산됨 (안 적으면 '-').
"""

import argparse
from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.time import now_utc
from app.db.session import SessionLocal
from app.models.ai_call import AiCall


def summarize(db: Session, *, days: int = 7, team_id: int | None = None) -> list[dict]:
    since = now_utc() - timedelta(days=days)
    failed = func.sum(case((AiCall.status == "FAILED", 1), else_=0))
    stmt = (
        select(
            AiCall.feature, AiCall.prompt_version, AiCall.model,
            func.count().label("calls"),
            failed.label("failed"),
            func.avg(AiCall.duration_ms).label("avg_ms"),
            func.percentile_cont(0.95).within_group(AiCall.duration_ms).label("p95_ms"),
            func.avg(AiCall.input_tokens).label("avg_in"),
            func.avg(func.coalesce(AiCall.output_tokens, 0) + func.coalesce(AiCall.thinking_tokens, 0)).label("avg_out"),
            func.sum(AiCall.cost_usd).label("cost"),
            func.avg(AiCall.cost_usd).label("avg_cost"),
            func.count(func.distinct(func.concat(AiCall.team_id, ":", func.date(AiCall.created_at)))).label("team_days"),
        )
        .where(AiCall.created_at >= since)
        .group_by(AiCall.feature, AiCall.prompt_version, AiCall.model)
        .order_by(AiCall.feature, AiCall.prompt_version)
    )
    if team_id is not None:
        stmt = stmt.where(AiCall.team_id == team_id)
    rows = []
    for r in db.execute(stmt):
        cost = float(r.cost) if r.cost is not None else None
        rows.append({
            "feature": r.feature, "prompt_version": r.prompt_version, "model": r.model, "calls": r.calls,
            "fail_rate": r.failed / r.calls, "avg_s": float(r.avg_ms) / 1000, "p95_s": float(r.p95_ms) / 1000,
            "avg_in": float(r.avg_in) if r.avg_in is not None else None, "avg_out": float(r.avg_out),
            "cost": cost, "avg_cost": float(r.avg_cost) if r.avg_cost is not None else None,
            "cost_per_team_day": cost / r.team_days if cost is not None and r.team_days else None,
        })
    return rows


def failures(db: Session, *, days: int = 7) -> list[tuple[str, str, int]]:
    since = now_utc() - timedelta(days=days)
    stmt = (
        select(AiCall.feature, AiCall.error_kind, func.count())
        .where(AiCall.created_at >= since, AiCall.status == "FAILED")
        .group_by(AiCall.feature, AiCall.error_kind)
        .order_by(func.count().desc())
    )
    return [tuple(r) for r in db.execute(stmt)]


def _fmt(v, spec: str) -> str:
    return "-" if v is None else format(v, spec)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--team", type=int)
    a = p.parse_args()
    with SessionLocal() as db:
        rows = summarize(db, days=a.days, team_id=a.team)
        fails = failures(db, days=a.days)
    print(f"최근 {a.days}일 AI 호출" + (f" (팀 {a.team})" if a.team else ""))
    head = f"{'기능':<9}{'버전':<7}{'호출':>6}{'실패율':>8}{'평균초':>8}{'p95초':>8}{'입력토큰':>9}{'출력토큰':>9}{'평균$':>11}{'팀·일$':>10}{'합계$':>10}  모델"
    print(head)
    for r in rows:
        print(f"{r['feature']:<9}{r['prompt_version']:<7}{r['calls']:>6}{r['fail_rate']:>8.1%}{r['avg_s']:>8.2f}"
              f"{r['p95_s']:>8.2f}{_fmt(r['avg_in'], '.0f'):>9}{_fmt(r['avg_out'], '.0f'):>9}"
              f"{_fmt(r['avg_cost'], '.6f'):>11}{_fmt(r['cost_per_team_day'], '.4f'):>10}{_fmt(r['cost'], '.4f'):>10}  {r['model']}")
    if not rows:
        print("(기록 없음)")
    if fails:
        print("\n실패 종류")
        for feature, kind, n in fails:
            print(f"  {feature:<9}{kind or '-':<12}{n:>5}")


if __name__ == "__main__":
    main()
