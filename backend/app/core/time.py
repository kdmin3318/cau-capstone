"""시간 계산. 판정과 날짜는 모두 한국 시간 기준입니다 (서버 시각, PRD 8장).

한국은 서머타임이 없어서 UTC+9 고정으로 계산합니다 (Windows에 시간대 DB가 없어도 동작).
"""

from datetime import UTC, date, datetime, time, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")
# 마감 날짜만 받으면 그날 23:59:59 (한국 시간)까지로 저장합니다.
DUE_TIME = time(23, 59, 59)


def now_utc() -> datetime:
    return datetime.now(UTC)


def today_kst(now: datetime | None = None) -> date:
    return (now or now_utc()).astimezone(KST).date()


def due_at_from_date(d: date) -> datetime:
    return datetime.combine(d, DUE_TIME, tzinfo=KST)


def kst_date(dt: datetime) -> date:
    return dt.astimezone(KST).date()
