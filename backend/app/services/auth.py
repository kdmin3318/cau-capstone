"""가입·로그인·비밀번호 재설정 로직.

라우터(app/api/routes)는 요청과 응답만 다루고, 실제 규칙은 여기에 모읍니다.
"""

import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    burn_password_check,
    hash_password,
    hash_reset_token,
    hash_verification_code,
    new_reset_token,
    new_verification_code,
    verify_password,
)
from app.models import EmailVerificationCode, PasswordResetToken, Team, TeamMember, User
from app.services.email import send_password_reset_email, send_verification_email

logger = logging.getLogger("app.auth")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_active_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User).where(
            func.lower(User.email) == normalize_email(email),
            User.deleted_at.is_(None),
        )
    )


def signup(db: Session, *, email: str, password: str, name: str, llm_consent: bool = False) -> User:
    settings = get_settings()
    email = normalize_email(email)
    now = datetime.now(UTC)
    # 탈퇴한 회원의 이메일은 다시 가입할 수 있습니다 (10/12 회의). 새 계정으로 만들어지고 예전 기록은 그대로 남습니다.
    existing = get_active_user_by_email(db, email)
    if existing is not None:
        # 남의 이메일로 가입만 해 두고 인증하지 않은 계정이 진짜 주인의 가입을 막지 않게:
        # 인증 코드 유효 시간이 지난 미인증 계정은 새 가입으로 대체합니다.
        stale = existing.email_verified_at is None and existing.created_at <= now - timedelta(
            minutes=settings.EMAIL_VERIFY_EXPIRE_MINUTES
        )
        if not stale:
            raise AppError(409, "EMAIL_TAKEN", "이미 가입된 이메일이에요.")
        existing.deleted_at = now
        existing.token_version += 1
        db.flush()

    user = User(email=email, password_hash=hash_password(password), name=name)
    # 가입과 동의를 한 요청에서 저장 (인준 #33: 따로 부르면 가입만 되고 동의 저장은 실패할 수 있음)
    if llm_consent:
        user.llm_consent_at = now
    if not settings.REQUIRE_EMAIL_VERIFICATION:
        user.email_verified_at = now
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # 같은 이메일로 거의 동시에 두 번 가입한 경우
        db.rollback()
        raise AppError(409, "EMAIL_TAKEN", "이미 가입된 이메일이에요.") from None
    db.refresh(user)
    if user.email_verified_at is None:
        try:
            _issue_verification_code(db, user)
        except Exception:
            # 메일 서버 문제로 가입까지 실패하면 안 됨. 화면에서 '코드 다시 받기'로 재시도
            db.rollback()
            logger.exception("인증 메일 발송 실패 (user_id=%s)", user.id)
    return user


# ---------- 이메일 인증 ----------

def _issue_verification_code(db: Session, user: User) -> None:
    """새 코드를 만들어 메일로 보냅니다. 예전 코드는 무효. 메일이 성공해야 저장."""
    settings = get_settings()
    now = datetime.now(UTC)
    db.execute(
        update(EmailVerificationCode)
        .where(EmailVerificationCode.user_id == user.id, EmailVerificationCode.used_at.is_(None))
        .values(used_at=now)
    )
    code = new_verification_code()
    db.add(
        EmailVerificationCode(
            user_id=user.id,
            code_hash=hash_verification_code(user.id, code),
            expires_at=now + timedelta(minutes=settings.EMAIL_VERIFY_EXPIRE_MINUTES),
        )
    )
    db.flush()
    send_verification_email(user.email, code, settings.EMAIL_VERIFY_EXPIRE_MINUTES)
    db.commit()


def resend_verification_code(db: Session, user: User) -> None:
    if user.email_verified_at is not None:
        raise AppError(409, "ALREADY_VERIFIED", "이미 인증된 이메일이에요.")
    settings = get_settings()
    last = db.scalar(
        select(func.max(EmailVerificationCode.created_at)).where(EmailVerificationCode.user_id == user.id)
    )
    if last is not None:
        wait = (last + timedelta(seconds=settings.EMAIL_VERIFY_RESEND_SECONDS) - datetime.now(UTC)).total_seconds()
        if wait > 0:
            raise AppError(429, "TOO_SOON", f"{int(wait) + 1}초 뒤에 다시 받을 수 있어요.")
    _issue_verification_code(db, user)


def confirm_email(db: Session, user: User, code: str) -> User:
    settings = get_settings()
    now = datetime.now(UTC)
    user = db.get(User, user.id, with_for_update=True)
    if user.email_verified_at is not None:
        return user
    row = db.scalar(
        select(EmailVerificationCode)
        .where(EmailVerificationCode.user_id == user.id, EmailVerificationCode.used_at.is_(None))
        .order_by(EmailVerificationCode.id.desc())
        .with_for_update()
    )
    if row is None or row.expires_at <= now or row.attempts >= settings.EMAIL_VERIFY_MAX_ATTEMPTS:
        raise AppError(400, "CODE_EXPIRED", "코드가 만료됐어요. 코드를 다시 받아 주세요.")
    if row.code_hash != hash_verification_code(user.id, code.strip()):
        row.attempts += 1
        left = settings.EMAIL_VERIFY_MAX_ATTEMPTS - row.attempts
        db.commit()
        if left <= 0:
            raise AppError(400, "CODE_EXPIRED", "여러 번 틀려서 코드가 만료됐어요. 코드를 다시 받아 주세요.")
        raise AppError(400, "CODE_INVALID", f"코드가 맞지 않아요. ({left}번 더 시도할 수 있어요)")
    row.used_at = now
    user.email_verified_at = now
    db.commit()
    db.refresh(user)
    return user


def require_verified(user: User) -> None:
    """프로젝트를 만들거나 참여하거나 들어가기 전에 호출."""
    if get_settings().REQUIRE_EMAIL_VERIFICATION and user.email_verified_at is None:
        raise AppError(403, "EMAIL_NOT_VERIFIED", "이메일 인증을 먼저 해 주세요.")


def authenticate(db: Session, *, email: str, password: str) -> User:
    """이메일·비밀번호가 맞으면 회원을, 아니면 INVALID_CREDENTIALS 에러를 냅니다.

    이메일이 없는 경우와 비밀번호가 틀린 경우를 같은 메시지로 응답합니다.
    """
    settings = get_settings()
    now = datetime.now(UTC)
    user = get_active_user_by_email(db, email)
    if user is None:
        burn_password_check(password)
        raise AppError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 맞지 않아요.")
    user = db.get(User, user.id, with_for_update=True)
    if user.locked_until is not None and user.locked_until > now:
        burn_password_check(password)
        minutes = int((user.locked_until - now).total_seconds() // 60) + 1
        raise AppError(
            429, "LOGIN_LOCKED", f"비밀번호를 여러 번 틀려서 잠시 막혔어요. {minutes}분 뒤에 다시 시도하거나 비밀번호를 재설정해 주세요."
        )
    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.LOGIN_MAX_FAILURES:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
            user.failed_login_count = 0
        db.commit()
        raise AppError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 맞지 않아요.")
    if user.failed_login_count or user.locked_until:
        user.failed_login_count = 0
        user.locked_until = None
        db.commit()
    return user


# ---------- 로그아웃·내 정보 ----------

def logout_everywhere(db: Session, user: User) -> None:
    """토큰을 서버에 저장하지 않으므로, 버전을 올려 지금까지 발급한 토큰을 모두 무효로 만듭니다 (모든 기기 로그아웃)."""
    user = db.get(User, user.id, with_for_update=True)
    user.token_version += 1
    db.commit()


_UNSET = object()


def update_profile(db: Session, user: User, *, name=_UNSET, contact_hours=_UNSET, bio=_UNSET) -> User:
    """보낸 칸만 바꿉니다. contact_hours·bio는 빈 값이면 지움."""
    user = db.get(User, user.id)
    if name is not _UNSET:
        user.name = name
    if contact_hours is not _UNSET:
        user.contact_hours = contact_hours or None
    if bio is not _UNSET:
        user.bio = bio or None
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, *, current_password: str, new_password: str) -> User:
    user = db.get(User, user.id, with_for_update=True)
    if not verify_password(current_password, user.password_hash):
        raise AppError(400, "WRONG_PASSWORD", "지금 비밀번호가 맞지 않아요.")
    user.password_hash = hash_password(new_password)
    user.token_version += 1  # 다른 기기는 로그아웃. 지금 기기는 새 토큰을 받음
    db.commit()
    db.refresh(user)
    return user


def withdraw(db: Session, user: User, *, password: str) -> None:
    """회원 탈퇴. 기록(작업·댓글·제출본)은 남고, 모든 팀에서 나가며 로그인할 수 없게 됩니다."""
    now = datetime.now(UTC)
    user = db.get(User, user.id, with_for_update=True)
    if not verify_password(password, user.password_hash):
        raise AppError(400, "WRONG_PASSWORD", "비밀번호가 맞지 않아요.")
    # 다른 팀원이 있는 팀의 조장이면 먼저 조장을 넘겨야 함 (조장 없는 팀이 생기지 않게)
    mates = aliased(TeamMember)
    leading = db.scalars(
        select(Team.name)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(
            TeamMember.user_id == user.id,
            TeamMember.role == "LEADER",
            TeamMember.left_at.is_(None),
            Team.deleted_at.is_(None),
            select(func.count())
            .select_from(mates)
            .where(mates.team_id == Team.id, mates.left_at.is_(None))
            .scalar_subquery()
            > 1,
        )
    ).all()
    if leading:
        raise AppError(
            409,
            "LEADER_MUST_TRANSFER",
            f"조장인 프로젝트({', '.join(leading)})의 조장을 다른 팀원에게 넘긴 뒤 탈퇴할 수 있어요.",
        )
    # 혼자 쓰던 프로젝트(남은 멤버가 나뿐)는 같이 정리. 다른 팀원이 있는 팀은 그대로 둠
    my_teams = select(TeamMember.team_id).where(TeamMember.user_id == user.id, TeamMember.left_at.is_(None))
    others = select(TeamMember.team_id).where(TeamMember.user_id != user.id, TeamMember.left_at.is_(None))
    db.execute(
        update(Team)
        .where(Team.id.in_(my_teams), Team.id.not_in(others), Team.deleted_at.is_(None))
        .values(deleted_at=now)
    )
    # 남아 있는 팀마다 끝나지 않은 작업의 담당을 뺌 (나가기·내보내기와 같은 규칙).
    # 안 빼면 탈퇴한 사람이 혼자 맡던 작업이 마감 때 미제출이 되고 팀원은 손댈 수 없음 (PR #21 리뷰)
    from app.services.team_admin import end_open_assignments

    from app.services.notifications import notify_unassigned

    for team_id in db.scalars(my_teams.where(TeamMember.team_id.in_(others))).all():
        released = end_open_assignments(db, team_id, user.id, reason="MEMBER_LEFT", actor_id=user.id)
        notify_unassigned(db, released, who_id=user.id, why="탈퇴해서")
    db.execute(
        update(TeamMember)
        .where(TeamMember.user_id == user.id, TeamMember.left_at.is_(None))
        .values(left_at=now)
    )
    user.deleted_at = now
    user.token_version += 1
    user.llm_consent_at = None
    db.commit()


def request_password_reset(db: Session, *, email: str) -> None:
    """재설정 메일을 보냅니다. 가입 여부와 상관없이 호출한 쪽에는 항상 같은 응답을 줍니다."""
    settings = get_settings()
    user = get_active_user_by_email(db, email)
    if user is None:
        return

    now = datetime.now(UTC)

    # 너무 자주 요청하면 새 메일을 보내지 않습니다 (메일 폭탄 방지).
    recent = db.scalar(
        select(PasswordResetToken.id).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.created_at
            > now - timedelta(seconds=settings.PASSWORD_RESET_RESEND_SECONDS),
        )
    )
    if recent is not None:
        return

    # 아직 쓰지 않은 예전 링크는 무효로 만듭니다. 가장 최근 메일의 링크만 동작합니다.
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw, token_hash = new_reset_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
    )
    db.flush()

    # 메일을 먼저 보내고, 성공했을 때만 저장합니다.
    # 발송이 실패했는데 토큰과 재전송 대기시간이 먼저 저장되면, 다시 요청해도
    # 대기시간에 걸려 메일은 안 가고 "보냈어요"만 받게 됩니다.
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={quote(raw)}"
    try:
        send_password_reset_email(user.email, link, settings.PASSWORD_RESET_EXPIRE_MINUTES)
    except Exception:
        db.rollback()
        raise
    db.commit()


def confirm_password_reset(db: Session, *, token: str, new_password: str) -> None:
    now = datetime.now(UTC)
    reset = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_reset_token(token))
        .with_for_update()
    )
    invalid = AppError(
        400, "RESET_TOKEN_INVALID", "링크가 만료됐거나 이미 사용됐어요. 다시 요청해 주세요."
    )
    if reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise invalid

    user = db.get(User, reset.user_id, with_for_update=True)
    if user is None or user.deleted_at is not None:
        raise invalid

    user.password_hash = hash_password(new_password)
    # 예전에 로그인해 둔 기기는 모두 로그아웃됩니다.
    user.token_version += 1
    # 잠금 안내가 '비밀번호를 재설정해 주세요'라서 재설정하면 바로 로그인되게 (메일함 주인만 할 수 있어 안전)
    user.failed_login_count = 0
    user.locked_until = None
    reset.used_at = now
    db.commit()


def completed_task_count(db: Session, user_id: int) -> int:
    """프로필의 '완료한 작업': 지금 담당 중인 작업 가운데 제출·완료된 것 (지운 작업·지운 프로젝트 제외)."""
    from app.models import Task, TaskAssignee
    from app.models.codes import DONE_STATUSES

    return db.scalar(
        select(func.count(func.distinct(Task.id)))
        .select_from(TaskAssignee)
        .join(Task, Task.id == TaskAssignee.task_id)
        .join(Team, Team.id == Task.team_id)
        .where(
            TaskAssignee.user_id == user_id,
            TaskAssignee.status == "ACTIVE",
            Task.deleted_at.is_(None),
            Team.deleted_at.is_(None),
            Task.status.in_(DONE_STATUSES),
        )
    ) or 0
