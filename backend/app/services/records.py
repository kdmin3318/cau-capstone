"""팀 기록 (11/12, 'AI 팀원 화면' 시안 '기록' 탭).

규칙
- 팀원 누구나 쓰고, 보고, 고칠 수 있음 (회의록을 같이 다듬는 곳). 지우기는 쓴 사람·조장만 (기록은 DB에 남김)
- 자동 저장: 바뀐 게 있을 때만 version +1. base_version을 보내면 그사이 다른 사람 저장과 겹칠 때 409
- 관련 작업은 같은 프로젝트의 지우지 않은 작업만 새로 연결. 연결된 뒤 지워진 작업은 '지운 작업'으로 보여 줌
- 만들거나 고치거나 지우면 팀 메모에 '기록 바뀜'을 남김 → 5분 뒤 AI 팀원이 읽고 메모를 고침 (services/memory.py)
- 카톡 대화 가져오기: 카카오톡 '대화 내보내기' txt를 '- 15:12 이름: 메시지' 줄로 정리해서 돌려줌 (저장은 안 함)
"""

import re
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import now_utc, today_kst
from app.models import RecordTask, Task, TeamRecord, User
from app.models.record import RECORD_KINDS
from app.schemas.record import RECORD_BODY_MAX
from app.services import memory
from app.services.projects import ProjectContext

KAKAO_MAX_BYTES = 2 * 1024 * 1024
PREVIEW_CHARS = 60


# ---------- 읽기 ----------

def _get(db: Session, ctx: ProjectContext, record_id: int, *, lock: bool = False) -> TeamRecord:
    stmt = select(TeamRecord).where(
        TeamRecord.id == record_id, TeamRecord.team_id == ctx.team.id, TeamRecord.deleted_at.is_(None)
    )
    if lock:
        stmt = stmt.with_for_update()
    r = db.scalar(stmt)
    if r is None:
        raise AppError(404, "RECORD_NOT_FOUND", "기록을 찾을 수 없어요.")
    return r


def task_map(db: Session, record_ids: list[int]) -> dict[int, list[Task]]:
    out: dict[int, list[Task]] = {i: [] for i in record_ids}
    if not record_ids:
        return out
    rows = db.execute(
        select(RecordTask.record_id, Task)
        .join(Task, Task.id == RecordTask.task_id)
        .where(RecordTask.record_id.in_(record_ids))
        .order_by(Task.id)
    ).all()
    for rid, task in rows:
        out[rid].append(task)
    return out


def users_by_id(db: Session, ids: set[int]) -> dict[int, User]:
    if not ids:
        return {}
    return {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))}


def preview(body: str) -> str:
    """마크다운 기호를 빼고 앞 60자 한 줄."""
    text = re.sub(r"^\s*(#{1,6}\s+|[-*+]\s+|>\s+|\d+\.\s+)", "", body, flags=re.MULTILINE)
    text = re.sub(r"[*_`~]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= PREVIEW_CHARS else text[: PREVIEW_CHARS - 1] + "…"


def list_records(db: Session, ctx: ProjectContext, *, kind: str | None, task_id: int | None) -> tuple[dict, list[TeamRecord]]:
    alive = [TeamRecord.team_id == ctx.team.id, TeamRecord.deleted_at.is_(None)]
    counts = {k: 0 for k in ("ALL", *RECORD_KINDS)}
    for k, n in db.execute(select(TeamRecord.kind, func.count()).where(*alive).group_by(TeamRecord.kind)):
        counts[k] = n
        counts["ALL"] += n
    stmt = select(TeamRecord).where(*alive)
    if kind:
        stmt = stmt.where(TeamRecord.kind == kind)
    if task_id is not None:
        stmt = stmt.where(TeamRecord.id.in_(select(RecordTask.record_id).where(RecordTask.task_id == task_id)))
    return counts, list(db.scalars(stmt.order_by(TeamRecord.occurred_on.desc(), TeamRecord.id.desc())))


def get_record(db: Session, ctx: ProjectContext, record_id: int) -> TeamRecord:
    return _get(db, ctx, record_id)


def can_delete(ctx: ProjectContext, r: TeamRecord) -> bool:
    return ctx.is_leader or r.created_by == ctx.member.user_id


# ---------- 쓰기 ----------

def _check_tasks(db: Session, ctx: ProjectContext, task_ids: list[int], keep: set[int] = frozenset()) -> None:
    """새로 연결하는 작업은 이 프로젝트의 지우지 않은 작업이어야 함. 이미 연결돼 있던 건(지워졌어도) 그대로 둘 수 있음."""
    new = [t for t in task_ids if t not in keep]
    if not new:
        return
    found = set(db.scalars(select(Task.id).where(Task.id.in_(new), Task.team_id == ctx.team.id, Task.deleted_at.is_(None))))
    if found != set(new):
        raise AppError(404, "TASK_NOT_FOUND", "연결할 작업을 찾을 수 없어요.")


def _set_tasks(db: Session, record: TeamRecord, task_ids: list[int]) -> bool:
    current = set(db.scalars(select(RecordTask.task_id).where(RecordTask.record_id == record.id)))
    wanted = set(task_ids)
    if current == wanted:
        return False
    for t in current - wanted:
        db.delete(db.get(RecordTask, (record.id, t)))
    for t in wanted - current:
        db.add(RecordTask(record_id=record.id, task_id=t))
    return True


def create_record(db: Session, ctx: ProjectContext, *, kind: str, title: str, source: str | None,
                  occurred_on: date | None, body: str, task_ids: list[int]) -> TeamRecord:
    _check_tasks(db, ctx, task_ids)
    me = ctx.member.user_id
    r = TeamRecord(team_id=ctx.team.id, kind=kind, title=title, source=source,
                   occurred_on=occurred_on or today_kst(), body=body, created_by=me, last_edited_by=me)
    db.add(r)
    db.flush()
    _set_tasks(db, r, task_ids)
    memory.mark_records_changed(db, ctx.team.id)
    db.commit()
    db.refresh(r)
    return r


def update_record(db: Session, ctx: ProjectContext, record_id: int, changes: dict, base_version: int | None) -> TeamRecord:
    r = _get(db, ctx, record_id, lock=True)
    if base_version is not None and base_version != r.version:
        raise AppError(409, "VERSION_CONFLICT", "다른 팀원이 먼저 저장했어요. 최신 내용을 불러온 뒤 다시 저장해 주세요.")
    changed = False
    if "task_ids" in changes and changes["task_ids"] is not None:
        current = set(db.scalars(select(RecordTask.task_id).where(RecordTask.record_id == r.id)))
        _check_tasks(db, ctx, changes["task_ids"], keep=current)
        changed |= _set_tasks(db, r, changes["task_ids"])
    for field in ("kind", "title", "body"):
        if changes.get(field) is not None and changes[field] != getattr(r, field):
            setattr(r, field, changes[field])
            changed = True
    if "source" in changes and changes["source"] != r.source:
        r.source = changes["source"]
        changed = True
    if "occurred_on" in changes:
        d = changes["occurred_on"] or today_kst()
        if d != r.occurred_on:
            r.occurred_on = d
            changed = True
    if changed:
        r.version += 1
        r.updated_at = now_utc()
        r.last_edited_by = ctx.member.user_id
        memory.mark_records_changed(db, ctx.team.id)
    db.commit()
    db.refresh(r)
    return r


def delete_record(db: Session, ctx: ProjectContext, record_id: int) -> None:
    r = _get(db, ctx, record_id, lock=True)
    if not can_delete(ctx, r):
        raise AppError(403, "FORBIDDEN", "기록은 쓴 사람이나 조장만 지울 수 있어요.")
    r.deleted_at = now_utc()
    memory.mark_records_changed(db, ctx.team.id)
    memory.forget_record(db, ctx.team.id, r.id, r.title)  # 그 기록에서만 나온 AI 메모 줄도 뺌 (동민 #32 리뷰)
    db.commit()


# ---------- 카톡 대화 가져오기 ----------

_KAKAO_TITLE = re.compile(r"^(.+?) 님과 카카오톡 대화\s*$")
# PC: --------------- 2026년 11월 17일 월요일 ---------------
_DATE_LINE = re.compile(r"^-*\s*(\d{4})년 (\d{1,2})월 (\d{1,2})일 \S+요일\s*-*$")
# PC: [현우] [오후 3:12] 메시지
_PC_MSG = re.compile(r"^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")
# 모바일: 2026. 11. 17. 오후 3:12, 현우 : 메시지   /  2026년 11월 17일 오후 3:12, 현우 : 메시지
_MOBILE_MSG = re.compile(
    r"^(\d{4})(?:\. |년 )(\d{1,2})(?:\. |월 )(\d{1,2})(?:\.|일) (오전|오후) (\d{1,2}):(\d{2}), (.+?) : (.*)$"
)
# 카톡 알림 줄은 **줄 전체가** 알림 형식일 때만 뺌 (인준 #31 리뷰: "채팅방 관리자가 발표 자료를 맡기로 했어요" 같은
# 대화가 빠지면 안 됨). 모바일은 앞에 '2026. 11. 12. 오후 3:12: '가 붙음
_SYSTEM = re.compile(
    r"(?:\d{4}\. \d{1,2}\. \d{1,2}\. (?:오전|오후) \d{1,2}:\d{2}:? )?"
    r"(?:\S.{0,40}님이 들어왔습니다|\S.{0,40}님이 나갔습니다|\S.{0,40}님이 \S.{0,200}님을 초대했습니다"
    r"|\S.{0,40}님을 내보냈습니다|채팅방 관리자가 메시지를 가렸습니다|저장한 날짜 ?:.*)\.?"
)
_WEEKDAY = "월화수목금토일"
TRIM_MARK = "(이 메시지의 앞부분은 길어서 뺐어요) … "


def _hm(ampm: str, h: str, m: str) -> str:
    hour = int(h) % 12 + (12 if ampm == "오후" else 0)
    return f"{hour:02d}:{m}"


def _date(y: str, m: str, d: str) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:  # 2월 30일처럼 없는 날짜 → 보통 글로 봄
        return None


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise AppError(400, "KAKAO_UNREADABLE", "파일 글자를 읽지 못했어요. 카카오톡 '대화 내보내기'로 받은 txt 파일을 올려 주세요.")


def parse_kakao(raw: bytes) -> dict:
    if len(raw) > KAKAO_MAX_BYTES:
        raise AppError(413, "KAKAO_TOO_LARGE", "파일이 너무 커요 (2MB까지). 필요한 기간만 다시 내보내 주세요.")
    lines = _decode(raw).replace("\x00", "").replace("\r\n", "\n").split("\n")
    title = "카톡 대화"
    day: date | None = None
    msgs: list[dict] = []  # {day, time, name, text}
    for line in lines:
        s = line.rstrip()
        if not s:
            continue
        if (m := _KAKAO_TITLE.match(s)) and not msgs:
            title = m.group(1).strip()[:100]
            continue
        if (m := _DATE_LINE.match(s)) and (d := _date(m.group(1), m.group(2), m.group(3))):
            day = d
            continue
        if m := _PC_MSG.match(s):
            msgs.append({"day": day, "time": _hm(m.group(2), m.group(3), m.group(4)), "name": m.group(1), "text": m.group(5)})
            continue
        if (m := _MOBILE_MSG.match(s)) and (d := _date(m.group(1), m.group(2), m.group(3))):
            day = d
            msgs.append({"day": day, "time": _hm(m.group(4), m.group(5), m.group(6)), "name": m.group(7), "text": m.group(8)})
            continue
        if _SYSTEM.fullmatch(s) or re.match(r"^\d{4}\. \d{1,2}\. \d{1,2}\. (오전|오후) \d{1,2}:\d{2}[^,]*$", s):
            continue  # 들어옴·나감 같은 알림, 날짜만 있는 줄
        if msgs:
            msgs[-1]["text"] += "\n" + s  # 여러 줄 메시지
    if not msgs:
        raise AppError(400, "KAKAO_NO_MESSAGES",
                       "대화를 찾지 못했어요. 카카오톡 채팅방 → 설정 → '대화 내보내기'로 받은 txt 파일인지 확인해 주세요.")

    def render(items: list[dict]) -> str:
        out: list[str] = []
        cur = object()
        for x in items:
            if x["day"] != cur:
                cur = x["day"]
                if cur is not None:
                    out.append(("\n" if out else "") + f"### {cur.month}/{cur.day} ({_WEEKDAY[cur.weekday()]})")
            text = x["text"].replace("\n", "\n  ")
            out.append(f"- {x['time']} {x['name']}: {text}")
        return "\n".join(out)

    # 길면 최근 대화를 남김 (요즘 정한 것이 더 중요)
    budget = RECORD_BODY_MAX - 100
    start = 0
    body = render(msgs)
    while len(body) > budget and start < len(msgs) - 1:
        start += max(1, (len(msgs) - start) // 10)
        body = render(msgs[start:])
    trimmed = False
    if len(body) > budget:
        # 메시지 하나가 혼자 너무 김 → 작성자·시각은 두고 그 메시지 앞부분만 뺌 (인준 #31 리뷰)
        last = dict(msgs[-1])
        last["text"] = TRIM_MARK + last["text"][len(body) - budget + len(TRIM_MARK):]
        body = render([last])
        trimmed = True
    if start:
        body = f"(앞부분 메시지 {start}개는 길어서 뺐어요)\n\n" + body
    first_day = next((x["day"] for x in msgs[start:] if x["day"]), None)
    return {"title": title, "occurred_on": first_day, "body": body,
            "message_count": len(msgs) - start, "omitted_count": start, "message_trimmed": trimmed}
