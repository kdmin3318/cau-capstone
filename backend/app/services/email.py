"""메일 발송.

메일 발송 서비스가 아직 정해지지 않아서, 지금은 서버 로그에 메일 내용을 찍습니다 (EMAIL_BACKEND=console).
서비스가 정해지면 send_email 안에 실제 발송 코드를 추가하면 됩니다.
"""

import logging

from app.core.config import get_settings

logger = logging.getLogger("app.email")


def send_email(to: str, subject: str, body: str) -> None:
    backend = get_settings().EMAIL_BACKEND
    if backend == "console":
        logger.warning("[메일 (console)] 받는 사람: %s | 제목: %s\n%s", to, subject, body)
        return
    raise RuntimeError(f"지원하지 않는 EMAIL_BACKEND: {backend}")


def send_password_reset_email(to: str, reset_link: str, expire_minutes: int) -> None:
    send_email(
        to,
        "[팀플 도구] 비밀번호 재설정 안내",
        "아래 링크에서 새 비밀번호를 설정해 주세요.\n"
        f"{reset_link}\n\n"
        f"링크는 {expire_minutes}분 동안, 한 번만 쓸 수 있어요.\n"
        "직접 요청하지 않았다면 이 메일은 무시해도 돼요.",
    )
