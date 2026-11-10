"""프로젝트(teams) 만들기·목록·참여·팀 홈."""

import secrets
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import now_utc
from app.models import Task, Team, TeamMember, User
from app.models.codes import DONE_STATUSES, LEADER, MEMBER

# 헷갈리는 글자(0과 O, 1과 I)를 뺀 대문자·숫자 32개
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_CODE_LENGTH = 8


@dataclass
class ProjectContext:
    """요청한 사람이 이 프로젝트 멤버임을 확인한 결과."""

    team: Team
    member: TeamMember

    @property
    def is_leader(self) -> bool:
        return self.member.role == LEADER


def new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_CODE_LENGTH))


def normalize_invite_code(code: str) -> str:
    return "".join(code.split()).upper().replace("-", "")


def create_project(db: Session, *, user: User, name: str, description: str | None) -> ProjectContext:
    """프로젝트와 조장 멤버를 한 번에 만듭니다. 초대 코드가 겹치면 새로 뽑습니다."""
    from app.services.auth import require_verified

    require_verified(user)
    for _ in range(5):
        team = Team(name=name, description=description, invite_code=new_invite_code(), created_by=user.id)
        db.add(team)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        member = TeamMember(team_id=team.id, user_id=user.id, role=LEADER)
        db.add(member)
        db.commit()
        db.refresh(team)
        db.refresh(member)
        return ProjectContext(team, member)
    raise RuntimeError("초대 코드를 만들지 못했습니다.")  # 32^8 경우의 수라 사실상 일어나지 않음


def get_project_context(db: Session, *, project_id: int, user: User) -> ProjectContext:
    from app.services.auth import require_verified

    require_verified(user)
    team = db.get(Team, project_id)
    if team is None or team.deleted_at is not None:
        raise AppError(404, "PROJECT_NOT_FOUND", "프로젝트를 찾을 수 없어요.")
    member = db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == project_id,
            TeamMember.user_id == user.id,
            TeamMember.left_at.is_(None),
        )
    )
    if member is None:
        raise AppError(403, "NOT_PROJECT_MEMBER", "이 프로젝트의 멤버가 아니에요.")
    return ProjectContext(team, member)


def _member_count_subquery():
    return (
        select(TeamMember.team_id, func.count().label("member_count"))
        .where(TeamMember.left_at.is_(None))
        .group_by(TeamMember.team_id)
        .subquery()
    )


def list_projects(db: Session, *, user: User) -> list[tuple[Team, TeamMember, int]]:
    counts = _member_count_subquery()
    rows = db.execute(
        select(Team, TeamMember, counts.c.member_count)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .join(counts, counts.c.team_id == Team.id)
        .where(
            TeamMember.user_id == user.id,
            TeamMember.left_at.is_(None),
            Team.deleted_at.is_(None),
        )
        .order_by(TeamMember.joined_at.desc(), Team.id.desc())
    ).all()
    return [(t, m, c) for t, m, c in rows]


def member_count(db: Session, team_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(TeamMember).where(
            TeamMember.team_id == team_id, TeamMember.left_at.is_(None)
        )
    ) or 0


def list_members(db: Session, team_id: int) -> list[tuple[TeamMember, User]]:
    rows = db.execute(
        select(TeamMember, User)
        .join(User, User.id == TeamMember.user_id)
        .where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None))
        # 조장 먼저, 그다음 들어온 순서
        .order_by((TeamMember.role == LEADER).desc(), TeamMember.joined_at, TeamMember.id)
    ).all()
    return [(m, u) for m, u in rows]


def progress(db: Session, team_id: int) -> tuple[int, int]:
    """(완료·제출된 작업 수, 전체 작업 수). 설계서 8.1."""
    done, total = db.execute(
        select(
            func.count().filter(Task.status.in_(DONE_STATUSES)),
            func.count(),
        ).where(Task.team_id == team_id, Task.deleted_at.is_(None))
    ).one()
    return done, total


def join_project(db: Session, *, user: User, invite_code: str) -> tuple[ProjectContext, bool]:
    from app.services.auth import require_verified

    require_verified(user)
    code = normalize_invite_code(invite_code)
    team = db.scalar(select(Team).where(Team.invite_code == code, Team.deleted_at.is_(None)))
    if team is None or (team.invite_expires_at is not None and team.invite_expires_at <= now_utc()):
        raise AppError(404, "INVITE_CODE_INVALID", "초대 코드가 맞지 않아요. 다시 확인해 주세요.")

    member = db.scalar(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user.id)
    )
    if member is not None and member.left_at is None:
        return ProjectContext(team, member), False
    if member is not None:
        # 나갔던 사람이 다시 들어오는 경우: 팀원으로 다시 합류
        member.left_at = None
        member.role = MEMBER
        member.joined_at = now_utc()
    else:
        member = TeamMember(team_id=team.id, user_id=user.id, role=MEMBER)
        db.add(member)
    try:
        db.commit()
    except IntegrityError:
        # 같은 사람이 거의 동시에 두 번 참여를 누른 경우
        db.rollback()
        member = db.scalar(
            select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user.id)
        )
        return ProjectContext(team, member), False
    db.refresh(member)
    return ProjectContext(team, member), True
