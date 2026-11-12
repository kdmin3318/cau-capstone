"""마감 자동 판정 (10/12 판정 규칙). 서버가 켜져 있는 동안 1분마다 돕니다.

대상: 마감 지남 + 아직 판정 안 함(judged_at 없음) + 삭제 안 됨 + 담당자 1명 이상
- 내용 있음(본문 공백 빼고 1자 이상 또는 링크 1개 이상) + 완료하기 안 함 → 자동 제출 → 제출됨
- 내용 없음 → 미제출
- 판정 규칙 자체는 services/task_state.judge_task 하나로, API 호출 때 하는 판정과 같습니다.

작업 하나씩 따로 저장하므로 한 작업에서 에러가 나도 나머지는 판정되고,
실패한 작업은 judged_at이 비어 있어서 다음 주기에 다시 시도합니다.
SKIP LOCKED로 잠그므로 서버를 여러 개 띄우거나 사용자가 같은 작업을 저장하는 중이어도 두 번 판정하지 않습니다.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.time import now_utc
from app.db.session import SessionLocal
from app.models import Task, TaskAssignee
from app.services import ai_check
from app.services.task_state import judge_task

logger = logging.getLogger("app.judgment")

BATCH_SIZE = 500


@dataclass
class CycleResult:
    judged: int = 0
    failed: int = 0
    ai_applied: int = 0


def due_task_ids(db: Session, now: datetime, limit: int = BATCH_SIZE) -> list[int]:
    has_assignee = exists().where(TaskAssignee.task_id == Task.id, TaskAssignee.status == "ACTIVE")
    return list(
        db.scalars(
            select(Task.id)
            .where(Task.due_at <= now, Task.judged_at.is_(None), Task.deleted_at.is_(None), has_assignee)
            .order_by(Task.due_at, Task.id)
            .limit(limit)
        )
    )


def run_judgment_cycle(now: datetime | None = None, session_factory: Callable[[], Session] = SessionLocal) -> CycleResult:
    """판정 한 번 돌리기. 테스트에서는 now를 넘겨 시각을 고정합니다."""
    now = now or now_utc()
    result = CycleResult()
    with session_factory() as db:
        ids = due_task_ids(db, now)
    for task_id in ids:
        with session_factory() as db:
            try:
                task = db.scalar(select(Task).where(Task.id == task_id).with_for_update(skip_locked=True))
                if task is None:  # 다른 곳에서 처리 중 → 다음 주기에
                    continue
                if judge_task(db, task, now):
                    db.commit()
                    result.judged += 1
                    logger.info("마감 판정: task=%s → %s", task.id, task.status)
                else:
                    db.rollback()
            except Exception:
                db.rollback()
                result.failed += 1
                logger.exception("마감 판정 실패: task=%s (다음 주기에 다시 시도)", task_id)
    # 자동 제출된 작업, 실패했던 AI 판정을 이어서 확인
    try:
        result.ai_applied = ai_check.process_pending(now, session_factory)
    except Exception:
        logger.exception("AI 재판정 단계 실패 (다음 주기에 다시 시도)")
    # 중간 점검·미제출 알림·24시간 응답 없음 → 조장 알림
    try:
        from app.services.notifications import run_alert_cycle

        run_alert_cycle(now, session_factory)
    except Exception:
        logger.exception("알림 단계 실패 (다음 주기에 다시 시도)")
    # 완료 조건을 비워 두고 저장한 작업: AI 팀원이 채우고 알림
    try:
        from app.services.criteria_ai import fill_empty_criteria_cycle

        fill_empty_criteria_cycle(now, session_factory)
    except Exception:
        logger.exception("완료 조건 자동 채우기 실패 (다음 주기에 다시 시도)")
    # 기록이 바뀌고 5분 조용한 팀: AI 팀원이 기록을 읽고 팀 메모를 고침
    try:
        from app.services.memory import run_memory_cycle

        run_memory_cycle(now, session_factory)
    except Exception:
        logger.exception("팀 메모 고치기 실패 (다음 주기에 다시 시도)")
    return result


async def judgment_loop(interval_seconds: int) -> None:
    """FastAPI가 켜져 있는 동안 interval_seconds마다 판정. DB 작업은 스레드에서 돌려 요청 처리를 막지 않습니다."""
    logger.info("마감 자동 판정 시작 (%s초마다)", interval_seconds)
    while True:
        try:
            await asyncio.to_thread(run_judgment_cycle)
        except Exception:  # DB가 잠깐 끊겨도 루프는 계속
            logger.exception("마감 판정 주기 실패 (다음 주기에 다시 시도)")
        await asyncio.sleep(interval_seconds)
