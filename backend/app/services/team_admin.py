"""팀 관리: 프로젝트 수정·삭제, 초대 코드 새로 만들기, 나가기, 내보내기, 조장 넘기기.

규칙
- 조장 없는 팀이 생기지 않게: 다른 팀원이 있으면 조장은 먼저 조장을 넘겨야 나갈 수 있음
- 나가거나 내보내진 사람이 맡던 **끝나지 않은** 작업은 담당에서 빠짐 (task_assignees ENDED).
  끝난 작업(완료·제출됨)의 담당 기록은 기여 기록으로 남김. 담당자가 비게 된 작업은 조장이 다시 지정
- 바뀐 담당은 task_edit_logs(ASSIGNEES)에 남겨서 최근 활동·기록에서 보임
- 같은 팀을 동시에 바꾸는 요청이 겹치지 않게 teams 행을 잠그고 처리
"""

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import now_utc
from app.models import Task, TaskAssignee, TaskEditLog, Team, TeamMember
from app.models.codes import DONE_STATUSES, LEADER, MEMBER
from app.services.projects import ProjectContext, new_invite_code


def _require_leader(ctx: ProjectContext, message: str = "조장만 할 수 있어요.") -> None:
    if not ctx.is_leader:
        raise AppError(403, "LEADER_ONLY", message)


def _lock_team(db: Session, ctx: ProjectContext) -> Team:
    team = db.get(Team, ctx.team.id, with_for_update=True, populate_existing=True)
    if team is None or team.deleted_at is not None:
        raise AppError(404, "PROJECT_NOT_FOUND", "프로젝트를 찾을 수 없어요.")
    # 잠그는 사이에 역할이 바뀌었을 수 있어서 내 멤버 정보를 다시 읽음
    db.refresh(ctx.member)
    if ctx.member.left_at is not None:
        raise AppError(403, "NOT_PROJECT_MEMBER", "이 프로젝트의 멤버가 아니에요.")
    return team


def _active_member(db: Session, team_id: int, user_id: int) -> TeamMember:
    m = db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.user_id == user_id, TeamMember.left_at.is_(None)
        )
    )
    if m is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "이 프로젝트의 팀원이 아니에요.")
    return m


def _other_member_count(db: Session, team_id: int, user_id: int) -> int:
    return db.scalar(
        select(func.count())
        .select_from(TeamMember)
        .where(TeamMember.team_id == team_id, TeamMember.user_id != user_id, TeamMember.left_at.is_(None))
    ) or 0


# ---------- 프로젝트 ----------

_UNSET = object()


def update_project(db: Session, ctx: ProjectContext, *, name=_UNSET, description=_UNSET) -> Team:
    _require_leader(ctx, "프로젝트 정보는 조장만 바꿀 수 있어요.")
    team = _lock_team(db, ctx)
    if name is not _UNSET:
        team.name = name
    if description is not _UNSET:
        team.description = description
    db.commit()
    db.refresh(team)
    return team


def delete_project(db: Session, ctx: ProjectContext, *, confirm_name: str) -> None:
    """조장만. 실수로 지우지 않게 프로젝트 이름을 그대로 입력해야 함. 기록은 DB에 남김(soft delete)."""
    _require_leader(ctx, "프로젝트는 조장만 삭제할 수 있어요.")
    team = _lock_team(db, ctx)
    if confirm_name.strip() != team.name:
        raise AppError(400, "CONFIRM_NAME_MISMATCH", "프로젝트 이름이 맞지 않아요. 이름을 그대로 입력해 주세요.")
    team.deleted_at = now_utc()
    db.commit()


def regenerate_invite_code(db: Session, ctx: ProjectContext) -> str:
    """예전 코드는 바로 못 쓰게 됨 (코드가 퍼졌거나 내보낸 사람이 다시 들어오는 걸 막을 때)."""
    _require_leader(ctx, "초대 코드는 조장만 새로 만들 수 있어요.")
    team = _lock_team(db, ctx)
    for _ in range(5):
        team.invite_code = new_invite_code()
        try:
            db.commit()
            return team.invite_code
        except IntegrityError:
            db.rollback()
            team = _lock_team(db, ctx)
    raise AppError(500, "INVITE_CODE_FAILED", "초대 코드를 만들지 못했어요. 다시 시도해 주세요.")


# ---------- 멤버 ----------

def end_open_assignments(db: Session, team_id: int, user_id: int, *, reason: str, actor_id: int) -> list[Task]:
    """끝나지 않은 작업에서 담당을 뺌. 담당을 뺀 작업들을 돌려줌."""
    now = now_utc()
    rows = db.execute(
        select(TaskAssignee, Task)
        .join(Task, Task.id == TaskAssignee.task_id)
        .where(
            TaskAssignee.team_id == team_id,
            TaskAssignee.user_id == user_id,
            TaskAssignee.status == "ACTIVE",
            Task.deleted_at.is_(None),
            Task.status.not_in(DONE_STATUSES),
        )
        .with_for_update(of=TaskAssignee)
    ).all()
    for assignee, task in rows:
        before = sorted(
            db.scalars(
                select(TaskAssignee.user_id).where(
                    TaskAssignee.task_id == task.id, TaskAssignee.status == "ACTIVE"
                )
            ).all()
        )
        assignee.status = "ENDED"
        assignee.ended_at = now
        assignee.end_reason = reason
        db.add(
            TaskEditLog(
                task_id=task.id,
                field="ASSIGNEES",
                old_value=before,
                new_value=[u for u in before if u != user_id],
                edited_by=actor_id,
            )
        )
    return [task for _, task in rows]


def leave_project(db: Session, ctx: ProjectContext) -> None:
    team = _lock_team(db, ctx)
    others = _other_member_count(db, team.id, ctx.member.user_id)
    if ctx.is_leader and others > 0:
        raise AppError(
            409, "LEADER_MUST_TRANSFER", "조장은 다른 팀원에게 조장을 넘긴 뒤 나갈 수 있어요."
        )
    released = end_open_assignments(db, team.id, ctx.member.user_id, reason="MEMBER_LEFT", actor_id=ctx.member.user_id)
    ctx.member.left_at = now_utc()
    from app.services.notifications import notify_unassigned

    notify_unassigned(db, released, who_id=ctx.member.user_id, why="프로젝트에서 나가서")
    if others == 0:
        team.deleted_at = now_utc()  # 마지막 사람이 나가면 아무도 못 들어가는 프로젝트라 같이 정리
    db.commit()


def remove_member(db: Session, ctx: ProjectContext, user_id: int) -> int:
    """조장이 팀원을 내보냄. 맡던 끝나지 않은 작업 수를 돌려줌 (화면 안내용)."""
    _require_leader(ctx, "팀원은 조장만 내보낼 수 있어요.")
    team = _lock_team(db, ctx)
    if user_id == ctx.member.user_id:
        raise AppError(400, "CANNOT_REMOVE_SELF", "나 자신은 내보낼 수 없어요. '프로젝트 나가기'를 써 주세요.")
    target = _active_member(db, team.id, user_id)
    released = end_open_assignments(db, team.id, user_id, reason="REMOVED", actor_id=ctx.member.user_id)
    target.left_at = now_utc()
    db.commit()
    return len(released)


def transfer_leader(db: Session, ctx: ProjectContext, user_id: int) -> None:
    _require_leader(ctx, "조장만 조장을 넘길 수 있어요.")
    team = _lock_team(db, ctx)
    if user_id == ctx.member.user_id:
        raise AppError(400, "ALREADY_LEADER", "이미 조장이에요.")
    target = _active_member(db, team.id, user_id)
    # 조장은 한 명: 내 역할을 먼저 내리고 상대를 올림
    db.execute(
        update(TeamMember)
        .where(TeamMember.team_id == team.id, TeamMember.role == LEADER, TeamMember.left_at.is_(None))
        .values(role=MEMBER)
    )
    db.flush()
    target.role = LEADER
    db.commit()
