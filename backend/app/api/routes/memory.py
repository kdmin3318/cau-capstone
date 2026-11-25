"""AI 팀원 기억 (11/17까지 이름은 '팀 메모', API 주소는 그대로 /memory) (11/12). 규칙은 services/memory.py 맨 위 설명 참고."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.routes.projects import Project
from app.models import MemoryRevision, TeamMemory, TeamRecord, User
from app.schemas.memory import (
    MemoryLine,
    MemoryOut,
    PendingInfo,
    RecordRef,
    RefreshInfo,
    MemoryRevert,
    MemorySave,
    RefreshOut,
    RevisionOut,
    RevisionSummary,
)
from app.schemas.project import PersonBrief
from app.services import memory as svc

router = APIRouter(prefix="/projects/{project_id}/memory", tags=["memory"])


def _people(db: Session, ids: set[int | None]) -> dict[int, PersonBrief]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {u.id: PersonBrief.of(u) for u in db.scalars(select(User).where(User.id.in_(ids)))}


def _records(db: Session, team_id: int, ids: set[int]) -> dict[int, RecordRef]:
    if not ids:
        return {}
    rows = db.scalars(select(TeamRecord).where(TeamRecord.team_id == team_id, TeamRecord.id.in_(ids)))
    return {r.id: RecordRef(id=r.id, title=r.title, kind=r.kind, deleted=r.deleted_at is not None) for r in rows}


def _out(db: Session, m: TeamMemory) -> MemoryOut:
    lines = svc.line_sources(db, m)
    who = _people(db, {m.updated_by} | {x["author_id"] for x in lines})
    pend, count, waiting = svc.unread(db, m)
    recs = _records(db, m.team_id, {i for x in lines for i in x["record_ids"]})
    return MemoryOut(
        body=m.body, version=m.version, updated_by=who.get(m.updated_by), updated_at=m.updated_at,
        ai_pending=svc.ai_pending(m), ai_available=svc.get_client() is not None,
        lines=[MemoryLine(index=x["index"], text=x["text"], section=x["section"], kind=x["kind"],
                          records=[recs[i] for i in x["record_ids"] if i in recs],
                          chat_message_ids=x["chat_message_ids"], author=who.get(x["author_id"]),
                          needs_check=x["needs_check"]) for x in lines],
        pending=PendingInfo(count=count, records=[RecordRef(id=r.id, title=r.title, kind=r.kind) for r in pend],
                            waiting_consent=waiting, estimated_seconds=svc.estimate_seconds(db, count)),
        refresh=RefreshInfo(status=svc.refresh_state(m), started_at=m.refresh_started_at,
                            finished_at=m.refresh_finished_at),
    )


def _rev(r: MemoryRevision, who: dict, recs: dict | None = None, *, full: bool = False):
    ids = [i for i in (r.record_ids or []) if isinstance(i, int)]
    chat = next((int(i.split(":", 1)[1]) for i in (r.record_ids or []) if isinstance(i, str) and i.startswith("chat:")), None)
    data = {"version": r.version, "source": r.source, "edited_by": who.get(r.edited_by), "summary": r.summary,
            "record_ids": ids, "records": [recs[i] for i in ids if recs and i in recs],
            "chat_message_id": chat, "created_at": r.created_at}
    return RevisionOut(**data, body=r.body) if full else RevisionSummary(**data)


@router.get("", response_model=MemoryOut, summary="AI 팀원 기억 열기 (처음이면 빈 칸 4개로 만듦)")
def get_memory(project_id: int, ctx: Project, db: DbSession) -> MemoryOut:
    m = svc.get_or_create(db, ctx.team.id)
    db.commit()
    return _out(db, m)


@router.put(
    "",
    response_model=MemoryOut,
    summary="AI 팀원 기억 저장 (팀원 누구나, 자동 저장)",
    description="글이 바뀌었을 때만 version +1 하고 버전 기록에 남겨요. base_version이 다르면 409.",
    responses={409: {"description": "VERSION_CONFLICT (다른 팀원이나 AI 팀원이 먼저 고침)"}},
)
def save_memory(project_id: int, body: MemorySave, ctx: Project, db: DbSession) -> MemoryOut:
    return _out(db, svc.save(db, ctx, body.body, body.base_version))


@router.get("/revisions", response_model=list[RevisionSummary], summary="버전 기록 (최신부터)")
def list_revisions(
    project_id: int, ctx: Project, db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[RevisionSummary]:
    rows = svc.revisions(db, ctx, limit)
    who = _people(db, {r.edited_by for r in rows})
    recs = _records(db, ctx.team.id, {i for r in rows for i in (r.record_ids or []) if isinstance(i, int)})
    return [_rev(r, who, recs) for r in rows]


@router.get("/revisions/{version}", response_model=RevisionOut, summary="그 버전의 기억 전체 (되돌리기 전에 보기)",
            responses={404: {"description": "REVISION_NOT_FOUND"}})
def get_revision(project_id: int, version: int, ctx: Project, db: DbSession) -> RevisionOut:
    r = svc.revision(db, ctx, version)
    recs = _records(db, ctx.team.id, {i for i in (r.record_ids or []) if isinstance(i, int)})
    return _rev(r, _people(db, {r.edited_by}), recs, full=True)


@router.post("/revert", response_model=MemoryOut, summary="예전 버전으로 되돌리기 (새 버전으로 남음)",
             responses={404: {"description": "REVISION_NOT_FOUND"}, 409: {"description": "VERSION_CONFLICT"}})
def revert_memory(project_id: int, body: MemoryRevert, ctx: Project, db: DbSession) -> MemoryOut:
    return _out(db, svc.revert(db, ctx, body.version, body.base_version))


@router.post(
    "/refresh",
    response_model=RefreshOut,
    summary="'지금 반영': AI 팀원이 새 기록을 읽고 기억을 고침 (자동으로는 안 고침, 11/15 회의)",
    description="AI가 안 읽은 기록이 없으면 그대로 돌려줘요 (changed=false). 기록이 많으면 3번까지 이어서 읽고, "
    "그래도 남으면 ai_pending=true. AI는 자기가 넣은 줄만 바꾸고, 사람 줄과 다르면 '(확인 필요)' 줄을 붙여요.",
    responses={409: {"description": "MEMORY_REFRESHING (다른 팀원이 누른 반영을 읽는 중. GET으로 다시 불러오기)"},
               429: {"description": "MEMORY_DAILY_LIMIT (팀 하루 AI 사용량을 다 씀). 나눠 읽는 중에 다 쓰면 거기까지만 하고 ai_pending=true"},
               502: {"description": "MEMORY_AI_FAILED (AI가 실패. 다시 누르면 됨)"}, 503: {"description": "MEMORY_AI_OFF"}},
)
def refresh_memory(project_id: int, ctx: Project, db: DbSession) -> RefreshOut:
    m, changed = svc.refresh_now(db, ctx)
    return RefreshOut(**_out(db, m).model_dump(), changed=changed)
