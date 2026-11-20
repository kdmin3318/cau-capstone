"""AI 기능별 운영 지표 (evals/metrics.md의 ✅ 항목). 실제 사용 기록(DB)에서 바로 계산.

    python -m app.scripts.ai_metrics            # 최근 30일
    python -m app.scripts.ai_metrics --days 7

속도·실패·비용은 python -m app.scripts.ai_usage (ai_calls).
"""

import argparse
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import now_utc
from app.db.session import SessionLocal
from app.models import (
    AiDeliverable,
    AssistantMessage,
    LlmEvaluation,
    LlmEvaluationItem,
    PlanDraft,
    Task,
)


def _ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def judge(db: Session, since) -> dict:
    rows = db.execute(
        select(LlmEvaluationItem.verdict, LlmEvaluationItem.quote_verified, LlmEvaluationItem.quote)
        .join(LlmEvaluation, LlmEvaluation.id == LlmEvaluationItem.evaluation_id)
        .where(LlmEvaluation.requested_at >= since)
    ).all()
    met = [r for r in rows if r.verdict == "MET"]
    quoted = [r for r in met if r.quote]
    return {
        "판정 항목 수": len(rows),
        "판단 불가 비율": _ratio(sum(r.verdict == "UNDETERMINED" for r in rows), len(rows)),
        "충족 비율": _ratio(len(met), len(rows)),
        "인용 확인율 (충족 중 인용 있는 것)": _ratio(sum(r.quote_verified for r in quoted), len(quoted)),
    }


def drafts(db: Session, since, kind: str) -> dict:
    rows = db.execute(select(PlanDraft.status, PlanDraft.data).where(PlanDraft.kind == kind, PlanDraft.created_at >= since)).all()
    applied = sum(r.status == "APPLIED" for r in rows)
    discarded = sum(r.status == "DISCARDED" for r in rows)
    out = {"초안 수": len(rows), "초안 반영률 (반영 / 반영+버림)": _ratio(applied, applied + discarded)}
    if kind == "REVISION":
        counts = [len((r.data or {}).get("changes", [])) for r in rows]
        out["제안당 변경 수"] = sum(counts) / len(counts) if counts else None
    return out


def chat(db: Session, since) -> dict:
    rows = db.execute(select(AssistantMessage.status, AssistantMessage.answer).where(
        AssistantMessage.kind == "ASK", AssistantMessage.created_at >= since)).all()
    done = [r for r in rows if r.status == "DONE"]
    wrote = [r for r in done if (r.answer or {}).get("memory_update")]
    undone = [r for r in wrote if r.answer["memory_update"].get("undone")]
    return {
        "질문 수": len(rows),
        "실패율": _ratio(len(rows) - len(done), len(rows)),
        "기억에 적은 대화 비율": _ratio(len(wrote), len(done)),
        "적은 것 되돌림률": _ratio(len(undone), len(wrote)),
    }


def deliverables(db: Session, since) -> dict:
    rows = list(db.scalars(select(AiDeliverable).where(AiDeliverable.created_at >= since,
                                                       AiDeliverable.status != "RUNNING")))  # 만드는 중은 빼고
    ok = [r for r in rows if r.status == "DONE"]
    parts = cited = used = picked = 0
    for r in ok:
        items = (r.content or {}).get("sections" if r.format == "REPORT" else "slides", [])
        parts += len(items)
        cited += sum(bool(i.get("sources")) for i in items)
        keys = {k for i in items for k in i.get("sources", [])}
        picked += len(r.source_keys)
        used += sum(s["key"] in keys for s in r.source_keys)
    made_tasks = {r.task_id for r in ok}
    done_tasks = set(db.scalars(select(Task.id).where(Task.id.in_(made_tasks), Task.status == "COMPLETED"))) if made_tasks else set()
    versions = [db.scalar(select(func.max(AiDeliverable.version)).where(AiDeliverable.task_id == t)) for t in done_tasks]
    return {
        "만든 결과물": len(ok),
        "실패율": _ratio(len(rows) - len(ok), len(rows)),
        "출처 단 비율 (절·슬라이드)": _ratio(cited, parts),
        "자료 반영률 (고른 자료 중 출처로 쓰인 것)": _ratio(used, picked),
        "완료율 (만든 작업 중 [완료])": _ratio(len(done_tasks), len(made_tasks)),
        "완료까지 평균 버전": sum(versions) / len(versions) if versions else None,
    }


def collect(db: Session, days: int = 30) -> dict[str, dict]:
    since = now_utc() - timedelta(days=days)
    return {
        "1. 완료 조건 판정": judge(db, since),
        "3. 첫 계획 초안": drafts(db, since, "INITIAL"),
        "5·6. 채팅 · 채팅 중 기억 쓰기": chat(db, since),
        "7. 대화 후 계획 수정": drafts(db, since, "REVISION"),
        "8. AI 팀원 결과물": deliverables(db, since),
    }


def _fmt(key: str, v) -> str:
    if v is None:
        return "- (기록 없음)"
    if "율" in key:
        return f"{v:.0%}"
    return f"{v:.1f}" if isinstance(v, float) else str(v)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=30)
    a = p.parse_args()
    with SessionLocal() as db:
        result = collect(db, a.days)
    print(f"최근 {a.days}일 AI 운영 지표 (목표는 evals/metrics.md)")
    for name, values in result.items():
        print(f"\n{name}")
        for k, v in values.items():
            print(f"  {k:<32}{_fmt(k, v)}")


if __name__ == "__main__":
    main()
