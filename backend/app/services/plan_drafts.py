"""계획 초안 서버 저장 (11/16 회의 '초안이 브라우저 메모리에만 있어서 새로고침하면 사라져요', 11/17 인준).

- 팀마다 종류별로 열린(OPEN) 초안은 하나. AI에게 새로 받으면 앞 초안은 DISCARDED
- data는 화면이 고친 모양 그대로 저장 (반영할 때 계획 넣기 규칙으로 검사)
- 고칠 때는 base_version으로 동시 수정을 막음 (409 VERSION_CONFLICT)
- 실제 작업 반영(계획 넣기)과 초안 저장은 따로. 반영하면 APPLIED → 같은 초안을 두 번 넣으면 409 PLAN_ALREADY_APPLIED
"""

import json

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import now_utc
from app.models import PlanDraft
from app.services.projects import ProjectContext

DATA_MAX = 200_000  # JSON 글자 수


def _size_ok(data: dict) -> None:
    if len(json.dumps(data, ensure_ascii=False)) > DATA_MAX:
        raise AppError(400, "PLAN_DRAFT_TOO_BIG", "초안이 너무 커요. 단계나 작업을 줄여 주세요.")


def replace_open(db: Session, ctx: ProjectContext, *, kind: str, data: dict) -> PlanDraft:
    """새 초안을 열린 초안으로 (앞 초안은 버림). commit까지."""
    _size_ok(data)
    db.execute(update(PlanDraft).where(PlanDraft.team_id == ctx.team.id, PlanDraft.kind == kind,
                                       PlanDraft.status == "OPEN")
               .values(status="DISCARDED", updated_at=now_utc()))
    d = PlanDraft(team_id=ctx.team.id, kind=kind, data=data, created_by=ctx.member.user_id,
                  updated_by=ctx.member.user_id)
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


def current(db: Session, ctx: ProjectContext, kind: str) -> PlanDraft:
    d = db.scalar(select(PlanDraft).where(PlanDraft.team_id == ctx.team.id, PlanDraft.kind == kind,
                                          PlanDraft.status == "OPEN"))
    if d is None:
        raise AppError(404, "PLAN_DRAFT_NOT_FOUND", "열려 있는 초안이 없어요.")
    return d


def _get(db: Session, ctx: ProjectContext, draft_id: int, *, lock: bool = True) -> PlanDraft:
    stmt = select(PlanDraft).where(PlanDraft.id == draft_id, PlanDraft.team_id == ctx.team.id)
    d = db.scalar(stmt.with_for_update() if lock else stmt)
    if d is None:
        raise AppError(404, "PLAN_DRAFT_NOT_FOUND", "초안을 찾을 수 없어요.")
    return d


def _closed(d: PlanDraft) -> AppError:
    if d.status == "APPLIED":
        return AppError(409, "PLAN_ALREADY_APPLIED", "이 초안은 이미 계획에 넣었어요.")
    return AppError(409, "PLAN_DRAFT_CLOSED", "버린 초안이에요. 새 초안을 받아 주세요.")


def save(db: Session, ctx: ProjectContext, draft_id: int, data: dict, base_version: int | None) -> PlanDraft:
    d = _get(db, ctx, draft_id)
    if d.status != "OPEN":
        raise _closed(d)
    if base_version is not None and base_version != d.version:
        raise AppError(409, "VERSION_CONFLICT", "그사이 다른 팀원이 초안을 고쳤어요. 최신 초안을 불러온 뒤 다시 저장해 주세요.")
    _size_ok(data)
    if data != d.data:
        d.data, d.version, d.updated_by, d.updated_at = data, d.version + 1, ctx.member.user_id, now_utc()
    db.commit()
    db.refresh(d)
    return d


def discard(db: Session, ctx: ProjectContext, draft_id: int) -> None:
    d = _get(db, ctx, draft_id)
    if d.status == "APPLIED":
        raise _closed(d)
    d.status, d.updated_at = "DISCARDED", now_utc()
    db.commit()


def lock_for_apply(db: Session, ctx: ProjectContext, draft_id: int, version: int | None) -> PlanDraft:
    """계획 넣기 직전: 초안 행을 잠가서 두 사람이 동시에 눌러도 한 번만 들어가게."""
    d = _get(db, ctx, draft_id)
    if d.status != "OPEN":
        raise _closed(d)
    if version is not None and version != d.version:
        raise AppError(409, "VERSION_CONFLICT", "그사이 다른 팀원이 초안을 고쳤어요. 최신 초안을 보고 다시 넣어 주세요.")
    return d


def mark_applied(d: PlanDraft, *, by: int) -> None:
    d.status, d.applied_by, d.applied_at, d.updated_at = "APPLIED", by, now_utc(), now_utc()
