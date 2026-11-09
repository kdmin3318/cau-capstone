"""메일 발송.

EMAIL_BACKEND=console: 서버 로그에 메일 내용을 찍습니다 (내 컴퓨터에서 개발할 때).
EMAIL_BACKEND=smtp: SMTP로 실제 발송합니다. Gmail(앱 비밀번호), Brevo 등 SMTP를 주는 서비스면 다 됩니다.
설정 방법은 backend/README.md의 "메일 보내기"를 보세요.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr

from app.core.config import get_settings

logger = logging.getLogger("app.email")

DEFAULT_SENDER_NAME = "팀온"


def _sender() -> str:
    s = get_settings()
    raw = s.SMTP_FROM or s.SMTP_USERNAME
    name, addr = parseaddr(raw)
    return formataddr((name or DEFAULT_SENDER_NAME, addr))


# 지금은 도메인 없이 새 Gmail 계정으로 보내서 처음엔 스팸함으로 갈 수 있음.
# '스팸 아님'을 한 번 누르면 그 뒤로는 받은편지함으로 옴 (11/10 동민)
SPAM_FOOTER = (
    "\n\n—\n팀온 · 이 메일이 스팸함에 있었다면 '스팸 아님'으로 표시해 주세요. "
    "다음 메일부터 받은편지함으로 와요."
)


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.EMAIL_BACKEND == "console":
        logger.warning("[메일 (console)] 받는 사람: %s | 제목: %s\n%s", to, subject, body)
        return

    msg = EmailMessage()
    msg["From"] = _sender()
    msg["To"] = to
    msg["Subject"] = subject
    # Date·Message-ID가 없으면 스팸 점수가 올라가서 직접 넣음
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=(parseaddr(_sender())[1].split("@")[-1] or None))
    msg.set_content(body + SPAM_FOOTER)

    context = ssl.create_default_context()
    if s.SMTP_USE_SSL:
        server = smtplib.SMTP_SSL(s.SMTP_HOST, s.SMTP_PORT, timeout=s.SMTP_TIMEOUT_SECONDS, context=context)
    else:
        server = smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=s.SMTP_TIMEOUT_SECONDS)
    with server:
        if not s.SMTP_USE_SSL:
            server.starttls(context=context)
        if s.SMTP_USERNAME:
            server.login(s.SMTP_USERNAME, s.SMTP_PASSWORD)
        server.send_message(msg)
    # 받는 사람 주소만 남기고 본문(재설정 링크)은 로그에 남기지 않습니다.
    logger.info("메일 보냄: %s | %s", to, subject)


def send_verification_email(to: str, code: str, expire_minutes: int) -> None:
    send_email(
        to,
        f"[팀온] 이메일 인증 코드 {code}",
        f"인증 코드: {code}\n\n"
        f"가입 화면에 이 6자리 코드를 입력해 주세요. 코드는 {expire_minutes}분 동안 쓸 수 있어요.\n"
        "직접 가입하지 않았다면 이 메일은 무시해도 돼요.",
    )


def send_password_reset_email(to: str, reset_link: str, expire_minutes: int) -> None:
    send_email(
        to,
        "[팀온] 비밀번호 재설정 안내",
        "아래 링크에서 새 비밀번호를 설정해 주세요.\n"
        f"{reset_link}\n\n"
        f"링크는 {expire_minutes}분 동안, 한 번만 쓸 수 있어요.\n"
        "직접 요청하지 않았다면 이 메일은 무시해도 돼요.",
    )
