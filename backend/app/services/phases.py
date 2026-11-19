"""큰 단계 (11/16 회의, 11/17 인준).

- 이름·설명·시작일·종료일·순서. 작업이 없는 단계도 있음 (daily는 가까운 작업만 만들고 나중은 큰 단계로 둠)
- 팀 홈에서 전체 단계 흐름: 단계마다 작업 수·끝난 작업 수, 오늘이 들어가는 단계 표시
- 단계를 지우면 작업은 그대로 남고 단계만 빠짐
- 팀원 누구나 고칠 수 있음 (계획 넣기를 팀원 누구나 하므로)
"""

from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, field_error
from app.core.time import now_utc, today_kst
from app.models import ProjectPhase, Task
from app.models.codes import DONE_STATUSES
from app.services.projects import ProjectContext

MAX_PHASES_PER_TEAM = 30


def _check(start: date, end: date, where: str = "") -> None:
    if end < start:
        raise field_error(f"{where}.end_date" if where else "end_date", "끝나는 날은 시작일보다 빠를 수 없어요.")


def next_position(db: Session, team_id: int) -> int:
    top = db.scalar(select(func.max(ProjectPhase.position)).where(ProjectPhase.team_id == team_id,
                                                                  ProjectPhase.deleted_at.is_(None)))
    return (top + 1) if top is not None else 0


def add(db: Session, ctx: ProjectContext, *, title: str, description: str, start_date: date, end_date: date,
        position: int | None = None, where: str = "") -> ProjectPhase:
    """commit은 부른 쪽이."""
    _check(start_date, end_date, where)
    n = db.scalar(select(func.count()).select_from(ProjectPhase).where(ProjectPhase.team_id == ctx.team.id,
                                                                      ProjectPhase.deleted_at.is_(None)))
    if n >= MAX_PHASES_PER_TEAM:
        raise AppError(400, "PHASE_TOO_MANY", f"단계는 {MAX_PHASES_PER_TEAM}개까지 만들 수 있어요.")
    ph = ProjectPhase(team_id=ctx.team.id, title=title[:80], description=(description or "")[:500],
                      start_date=start_date, end_date=end_date,
                      position=next_position(db, ctx.team.id) if position is None else position,
                      created_by=ctx.member.user_id)
    db.add(ph)
    db.flush()
    return ph


def get(db: Session, ctx: ProjectContext, phase_id: int, *, lock: bool = False) -> ProjectPhase:
    stmt = select(ProjectPhase).where(ProjectPhase.id == phase_id, ProjectPhase.team_id == ctx.team.id,
                                      ProjectPhase.deleted_at.is_(None))
    ph = db.scalar(stmt.with_for_update() if lock else stmt)
    if ph is None:
        raise AppError(404, "PHASE_NOT_FOUND", "단계를 찾을 수 없어요.")
    return ph


def list_with_progress(db: Session, ctx: ProjectContext) -> list[dict]:
    phases = list(db.scalars(select(ProjectPhase).where(ProjectPhase.team_id == ctx.team.id,
                                                        ProjectPhase.deleted_at.is_(None))
                             .order_by(ProjectPhase.position, ProjectPhase.start_date, ProjectPhase.id)))
    counts = {pid: (total, done) for pid, total, done in db.execute(
        select(Task.phase_id, func.count(), func.sum(case((Task.status.in_(DONE_STATUSES), 1), else_=0)))
        .where(Task.team_id == ctx.team.id, Task.deleted_at.is_(None), Task.phase_id.is_not(None))
        .group_by(Task.phase_id))}
    today = today_kst()
    return [{"phase": p, "task_count": counts.get(p.id, (0, 0))[0], "done_count": int(counts.get(p.id, (0, 0))[1] or 0),
             "current": p.start_date <= today <= p.end_date} for p in phases]


def create(db: Session, ctx: ProjectContext, data) -> ProjectPhase:
    ph = add(db, ctx, title=data.title, description=data.description or "", start_date=data.start_date,
             end_date=data.end_date, position=data.position)
    db.commit()
    db.refresh(ph)
    return ph


def update(db: Session, ctx: ProjectContext, phase_id: int, data) -> ProjectPhase:
    ph = get(db, ctx, phase_id, lock=True)
    fields = data.model_fields_set
    for f in ("title", "description", "start_date", "end_date", "position"):
        if f in fields and getattr(data, f) is not None:
            setattr(ph, f, getattr(data, f))
    _check(ph.start_date, ph.end_date)
    ph.updated_at = now_utc()
    db.commit()
    db.refresh(ph)
    return ph


def reorder(db: Session, ctx: ProjectContext, ids: list[int]) -> None:
    phases = {p.id: p for p in db.scalars(select(ProjectPhase).where(
        ProjectPhase.team_id == ctx.team.id, ProjectPhase.deleted_at.is_(None)).with_for_update())}
    if set(ids) != set(phases) or len(ids) != len(set(ids)):
        raise field_error("ids", "이 프로젝트의 단계를 모두 한 번씩 보내 주세요.")
    for i, pid in enumerate(ids):
        phases[pid].position = i
    db.commit()


def delete(db: Session, ctx: ProjectContext, phase_id: int) -> None:
    from sqlalchemy import update as sql_update

    ph = get(db, ctx, phase_id, lock=True)
    ph.deleted_at = now_utc()
    db.execute(sql_update(Task).where(Task.phase_id == ph.id).values(phase_id=None))
    db.commit()
