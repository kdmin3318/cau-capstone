"""계획 초안 서버 저장 (11/16 회의 '초안이 브라우저 메모리에만 있어서 새로고침하면 사라져요', 11/17 인준).

- 팀마다 종류별로 열린(OPEN) 초안은 하나. AI에게 새로 받으면 앞 초안은 DISCARDED
- data는 화면이 고친 모양 그대로 저장 (반영할 때 계획 넣기 규칙으로 검사)
- 고칠 때는 base_version으로 동시 수정을 막음 (409 VERSION_CONFLICT)
- 실제 작업 반영(계획 넣기)과 초안 저장은 따로. 반영하면 APPLIED → 같은 초안을 두 번 넣으면 409 PLAN_ALREADY_APPLIED
- 11/20 동민 리뷰: 남이 고치던 초안이 [다시 만들기] 한 번에 DISCARDED 되던 문제
  - 열린 초안을 새로 받거나 버리는 건 그 초안을 만든 사람이나 조장만 (403 PLAN_DRAFT_OWNED).
    다른 팀원은 보고 고치기(저장, base_version으로 보호)만
  - 만든 사람·조장이라도 다른 사람이 IN_USE 안에 고쳤으면 한 번 멈춤 (409 PLAN_DRAFT_IN_USE).
    화면이 "○○님이 고치는 중이에요. 그래도 새로 받을까요?"를 묻고 force=true로 다시 보내면 진행
  - AI를 부르기 전에 한 번(횟수·비용 아끼기), 저장 직전에 행을 잠그고 한 번 더 (AI가 답하는 사이에 바뀐 경우)
"""

import json
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import now_utc
from app.models import PlanDraft, User
from app.services.projects import ProjectContext

DATA_MAX = 200_000  # JSON 글자 수
IN_USE = timedelta(minutes=3)  # 다른 사람이 이 안에 고쳤으면 '고치는 중'


def _size_ok(data: dict) -> None:
    if len(json.dumps(data, ensure_ascii=False)) > DATA_MAX:
        raise AppError(400, "PLAN_DRAFT_TOO_BIG", "초안이 너무 커요. 단계나 작업을 줄여 주세요.")


def _name(db: Session, user_id: int | None) -> str:
    u = db.get(User, user_id) if user_id else None
    return u.name if u else "다른 팀원"


def can_replace(ctx: ProjectContext, d: PlanDraft) -> bool:
    """이 초안을 새로 받거나 버릴 수 있는 사람: 만든 사람 · 조장."""
    return ctx.is_leader or d.created_by == ctx.member.user_id


def check_replace(db: Session, ctx: ProjectContext, d: PlanDraft | None, *, force: bool = False) -> None:
    """열린 초안 d를 버려도 되는지. 안 되면 AppError."""
    if d is None or d.status != "OPEN":
        return
    if not can_replace(ctx, d):
        raise AppError(403, "PLAN_DRAFT_OWNED",
                       f"{_name(db, d.created_by)}님이 만든 초안이 열려 있어요. 새로 받거나 버리는 건 만든 사람이나 조장만 할 수 있어요.")
    me = ctx.member.user_id
    if not force and d.updated_by not in (None, me) and now_utc() - d.updated_at < IN_USE:
        raise AppError(409, "PLAN_DRAFT_IN_USE",
                       f"{_name(db, d.updated_by)}님이 방금 이 초안을 고쳤어요. 새로 받으면 고친 내용이 사라져요. 그래도 새로 받을까요?")


def open_draft(db: Session, ctx: ProjectContext, kind: str, *, lock: bool = False) -> PlanDraft | None:
    stmt = select(PlanDraft).where(PlanDraft.team_id == ctx.team.id, PlanDraft.kind == kind, PlanDraft.status == "OPEN")
    return db.scalar(stmt.with_for_update() if lock else stmt)


def guard_replace(db: Session, ctx: ProjectContext, kind: str, *, force: bool = False) -> None:
    """AI를 부르기 전에: 지금 열린 초안을 내가 바꿔도 되나."""
    check_replace(db, ctx, open_draft(db, ctx, kind), force=force)


def replace_open(db: Session, ctx: ProjectContext, *, kind: str, data: dict, force: bool = False) -> PlanDraft:
    """새 초안을 열린 초안으로 (앞 초안은 버림). commit까지. 앞 초안을 잠그고 다시 확인."""
    _size_ok(data)
    check_replace(db, ctx, open_draft(db, ctx, kind, lock=True), force=force)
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


def discard(db: Session, ctx: ProjectContext, draft_id: int, *, force: bool = False) -> None:
    d = _get(db, ctx, draft_id)
    if d.status == "APPLIED":
        raise _closed(d)
    check_replace(db, ctx, d, force=force)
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
