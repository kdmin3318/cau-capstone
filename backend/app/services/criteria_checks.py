"""완료 조건 체크 (12/2 단톡 동민·인준, 12/4).

조건마다 체크 상태는 세 가지:
  - 체크됨: 사람이 직접 체크했거나, 사람이 손대지 않았고 최근 AI 확인이 충족(MET)
  - 안 됨: 사람이 직접 풀었거나, 사람이 손대지 않았고 최근 AI 확인이 미충족(NOT_MET)
  - 모름: 사람이 손대지 않았고 AI가 판단 불가이거나 아직 확인 전

AI는 체크를 도와주고 사람이 최종으로 고침. 제출한 뒤(판정이 끝난 뒤)에는 체크로 상태가 정해짐:
  - 전부 체크됨 → 완료(COMPLETED, 화면엔 '제출됨')
  - 하나라도 '안 됨' → 제출됨(일부 미충족)
  - 나머지('모름'만 남음) → 제출됨 그대로 (판단 불가로 성실한 사람을 잡지 않음, US-08 ③)
보완 필요(NEEDS_REVISION)·작성 중 같은 상태는 체크로 바꾸지 않음 (다시 완료하기를 눌러야 함).
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import LlmEvaluation, Submission, Task, TaskEditLog
from app.models.codes import COMPLETED, SUBMITTED, SUBMITTED_PARTIAL
from app.services import ai_check, task_state

CHECKED, FAILED, UNKNOWN = "CHECKED", "FAILED", "UNKNOWN"
AFTER_SUBMIT = (COMPLETED, SUBMITTED, SUBMITTED_PARTIAL)


def manual_of(task: Task) -> dict[int, bool]:
    """사람이 직접 고친 체크 (지금 조건 문구와 같은 것만)."""
    criteria = list(task.completion_criteria or [])
    out: dict[int, bool] = {}
    for k, v in (task.criteria_checks or {}).items():
        try:
            i = int(k)
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(criteria) and isinstance(v, dict) and v.get("text") == criteria[i]:
            out[i] = bool(v.get("checked"))
    return out


def ai_verdicts(db: Session, task: Task, ev: LlmEvaluation | None) -> dict[int, str]:
    """AI 확인 결과 (끝났고, 그 뒤 조건이 안 바뀐 것만)."""
    if ev is None or ev.status != "DONE" or list(ev.criteria_snapshot or []) != list(task.completion_criteria or []):
        return {}
    db.flush()  # 세션이 autoflush를 끄고 있어서, 방금 만든 판정 결과 줄을 읽으려면 먼저 내보내야 함
    return {it.criterion_index: it.verdict for it in ai_check.items_of(db, ev.id)}


def states(db: Session, task: Task, ev: LlmEvaluation | None = None, *, use_latest: bool = True) -> list[dict]:
    """조건마다 {index, criterion, state, checked, source}. source: MANUAL(사람) / AI / None."""
    if ev is None and use_latest:
        ev = ai_check.latest_check(db, task.id)
    manual = manual_of(task)
    ai = ai_verdicts(db, task, ev)
    out = []
    for i, c in enumerate(task.completion_criteria or []):
        if i in manual:
            st, src = (CHECKED if manual[i] else FAILED), "MANUAL"
        elif ai.get(i) == "MET":
            st, src = CHECKED, "AI"
        elif ai.get(i) == "NOT_MET":
            st, src = FAILED, "AI"
        else:
            st, src = UNKNOWN, ("AI" if i in ai else None)
        out.append({"index": i, "criterion": c, "state": st, "checked": st == CHECKED, "source": src})
    return out


def verdict(rows: list[dict]) -> str:
    """ALL_CHECKED / HAS_FAILED / ONLY_UNKNOWN."""
    if rows and all(r["state"] == CHECKED for r in rows):
        return "ALL_CHECKED"
    if any(r["state"] == FAILED for r in rows):
        return "HAS_FAILED"
    return "ONLY_UNKNOWN"


def _judge_pending(db: Session, task: Task) -> bool:
    """마지막 제출본의 AI 판정이 아직 안 끝났는지 (끝나면 판정이 체크까지 보고 상태를 정함)."""
    latest = db.scalar(
        select(Submission.id).where(Submission.task_id == task.id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc()).limit(1)
    )
    if latest is None:
        return False
    st = db.scalar(
        select(LlmEvaluation.status).where(LlmEvaluation.submission_id == latest, LlmEvaluation.purpose == "JUDGE")
        .order_by(LlmEvaluation.id.desc()).limit(1)
    )
    return st in ("PENDING", "FAILED")


def apply_to_status(db: Session, task: Task, *, changed_by: int | None) -> None:
    """제출한 뒤라면 체크로 상태를 다시 정함 (사람이 체크를 고쳤을 때)."""
    if task.status not in AFTER_SUBMIT or not task.completion_criteria or _judge_pending(db, task):
        return
    v = verdict(states(db, task))
    to = COMPLETED if v == "ALL_CHECKED" else SUBMITTED_PARTIAL if v == "HAS_FAILED" else SUBMITTED
    task_state.set_status(db, task, to, "MANUAL_CORRECTION", changed_by=changed_by)


def set_check(db: Session, task: Task, *, index: int, criterion: str, checked: bool, user_id: int, now: datetime) -> None:
    """한 조건을 직접 체크·해제 (task 행은 잠근 상태로 불러야 함). 화면이 본 문구와 지금 문구가 다르면 409."""
    criteria = list(task.completion_criteria or [])
    if not 0 <= index < len(criteria):
        raise AppError(404, "CRITERION_NOT_FOUND", "그 완료 조건이 없어요.")
    if criteria[index] != criterion:
        raise AppError(409, "CRITERIA_CHANGED", "그사이 완료 조건이 바뀌었어요. 새로고침해 주세요.")
    before = states(db, task)[index]
    checks = dict(task.criteria_checks or {})
    checks[str(index)] = {"text": criterion, "checked": checked, "by": user_id, "at": now.isoformat()}
    task.criteria_checks = checks
    if before["checked"] != checked:  # 활동 기록에 남김 → 조장도 '누가 직접 체크했는지' 봄 (12/4 동민: 잠수 방지)
        keep = ("index", "criterion", "checked", "source")
        db.add(TaskEditLog(task_id=task.id, field="CRITERIA_CHECK", old_value={k: before[k] for k in keep},
                           new_value={"index": index, "criterion": criterion, "checked": checked, "source": "MANUAL"},
                           edited_by=user_id))
    apply_to_status(db, task, changed_by=user_id)


def overrides_ai(db: Session, task: Task, ev: LlmEvaluation | None) -> bool:
    """사람이 직접 고친 체크가 AI 판정과 다른지 (그럼 판정 뒤 상태 이유를 '사람이 고침'으로)."""
    ai = ai_verdicts(db, task, ev)
    return any((ai.get(i) == "MET") != v for i, v in manual_of(task).items())
