"""users · 회원 (DB 설계서 v0.5 3.1)."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

USER_ROLES = ("STUDENT", "PROFESSOR", "ADMIN")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('STUDENT', 'PROFESSOR', 'ADMIN')", name="ck_users_role"
        ),
        # 대소문자만 다른 같은 이메일로 두 번 가입하지 못하게 (설계서 6.1).
        # 탈퇴한 회원(deleted_at 있음)은 빼고 검사해서, 같은 이메일로 다시 가입할 수 있음 (10/12 회의).
        Index(
            "uq_users_email_lower_active",
            func.lower(text("email")),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, server_default="STUDENT")

    # 비밀번호를 바꾸면 1 올려서, 그 전에 발급한 로그인 토큰을 모두 무효로 만듭니다.
    # (설계서 v0.5에 없는 컬럼. v0.6에 추가 예정)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    llm_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone_number: Mapped[str | None] = mapped_column(String(20))
    kakao_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
