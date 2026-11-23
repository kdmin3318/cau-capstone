"""팀 기록 (11/12, 'AI 팀원 화면' 시안 '기록' 탭). 규칙은 services/records.py 맨 위 설명 참고."""

from typing import Annotated

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.api.routes.projects import Project
from app.models import TeamRecord
from app.schemas.project import PersonBrief, TaskBrief
from app.schemas.record import (
    KakaoImportOut,
    RecordCreate,
    RecordKind,
    RecordList,
    RecordOut,
    RecordSummary,
    RecordUpdate,
)
from app.services import records as svc
from app.services.projects import ProjectContext

router = APIRouter(prefix="/projects/{project_id}/records", tags=["records"])

_errors = {
    404: {"description": "RECORD_NOT_FOUND · TASK_NOT_FOUND (연결할 작업이 이 프로젝트에 없음)"},
}


def _person(users: dict, uid: int) -> PersonBrief:
    u = users.get(uid)
    return PersonBrief.of(u) if u else PersonBrief(user_id=uid, name="(알 수 없음)")


def _summaries(db: Session, rows: list[TeamRecord]) -> list[RecordSummary]:
    tasks = svc.task_map(db, [r.id for r in rows])
    users = svc.users_by_id(db, {r.created_by for r in rows})
    return [
        RecordSummary(
            id=r.id, kind=r.kind, title=r.title, preview=svc.preview(r.body), source=r.source,
            occurred_on=r.occurred_on, created_by=_person(users, r.created_by), updated_at=r.updated_at,
            tasks=[TaskBrief(id=t.id, title=t.title, deleted=t.deleted_at is not None) for t in tasks[r.id]],
        )
        for r in rows
    ]


def _out(db: Session, ctx: ProjectContext, r: TeamRecord) -> RecordOut:
    base = _summaries(db, [r])[0]
    users = svc.users_by_id(db, {r.last_edited_by})
    return RecordOut(**base.model_dump(), body=r.body, version=r.version,
                     last_edited_by=_person(users, r.last_edited_by), can_delete=svc.can_delete(ctx, r))


@router.get("", response_model=RecordList, summary="기록 목록 (날짜 최신순) + 종류별 개수")
def list_records(
    project_id: int, ctx: Project, db: DbSession,
    kind: Annotated[RecordKind | None, Query(description="종류 탭")] = None,
    task_id: Annotated[int | None, Query(description="이 작업과 연결된 기록만 (작업 페이지 '관련 기록')")] = None,
    limit: Annotated[int | None, Query(ge=1, le=200, description="앞에서 몇 개만 (작업 페이지는 3 → total로 '전체 보기')")] = None,
) -> RecordList:
    counts, rows = svc.list_records(db, ctx, kind=kind, task_id=task_id)
    return RecordList(counts=counts, total=len(rows), items=_summaries(db, rows[:limit] if limit else rows))


@router.post("", response_model=RecordOut, status_code=status.HTTP_201_CREATED, summary="새 기록", responses=_errors)
def create_record(project_id: int, body: RecordCreate, ctx: Project, db: DbSession) -> RecordOut:
    r = svc.create_record(db, ctx, kind=body.kind, title=body.title, source=body.source,
                          occurred_on=body.occurred_on, body=body.body, task_ids=body.task_ids)
    return _out(db, ctx, r)


@router.post(
    "/import-kakao",
    response_model=KakaoImportOut,
    summary="카톡 대화 txt 정리 (저장 안 함)",
    description="카카오톡 채팅방 → '대화 내보내기' txt (PC·모바일). '- 15:12 이름: 메시지' 줄로 정리해서 돌려줘요. "
    "새 기록 창(종류 CHAT)에 채워 넣고, 필요 없는 부분을 지운 뒤 저장하세요. 2MB까지, 길면 최근 대화를 남김.",
    responses={400: {"description": "KAKAO_UNREADABLE · KAKAO_NO_MESSAGES"}, 413: {"description": "KAKAO_TOO_LARGE"}},
)
def import_kakao(project_id: int, ctx: Project, file: UploadFile = File(...)) -> KakaoImportOut:
    raw = file.file.read(svc.KAKAO_MAX_BYTES + 1)
    return KakaoImportOut(**svc.parse_kakao(raw))


@router.get("/{record_id}", response_model=RecordOut, summary="기록 열기", responses=_errors)
def get_record(project_id: int, record_id: int, ctx: Project, db: DbSession) -> RecordOut:
    return _out(db, ctx, svc.get_record(db, ctx, record_id))


@router.patch(
    "/{record_id}",
    response_model=RecordOut,
    summary="기록 고치기 (자동 저장, 팀원 누구나)",
    description="보낸 칸만 바꿔요. 바뀐 게 있을 때만 version +1. base_version을 보내면 겹친 저장을 409로 막아요.",
    responses={**_errors, 409: {"description": "VERSION_CONFLICT"}},
)
def update_record(project_id: int, record_id: int, body: RecordUpdate, ctx: Project, db: DbSession) -> RecordOut:
    changes = body.model_dump(include=body.model_fields_set - {"base_version"})
    r = svc.update_record(db, ctx, record_id, changes, body.base_version)
    return _out(db, ctx, r)


@router.delete(
    "/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="기록 지우기 (쓴 사람·조장)",
    responses={**_errors, 403: {"description": "FORBIDDEN"}},
)
def delete_record(project_id: int, record_id: int, ctx: Project, db: DbSession) -> Response:
    svc.delete_record(db, ctx, record_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
