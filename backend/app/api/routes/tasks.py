from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse, Response

from app.api.deps import CurrentUser, DbSession, get_project
from app.schemas.task import (
    CriterionCheckSave,
    DeliverableOut,
    DeliverableRequest,
    DeliverableSource,
    DeliverableState,
    PersonRef,
    PageRevisionOut,
    PageRevisionSummary,
    AiCheckOut,
    FileOut,
    CommentCreate,
    CommentOut,
    CommentUpdate,
    LinkCreate,
    LinkOut,
    PageSave,
    PageSaveResult,
    TaskCreate,
    TaskDetail,
    TaskSummary,
    TaskUpdate,
)
from app.services import comments as comment_service
from app.services import files as file_service
from app.services.storage import get_storage
from app.services import task_view
from app.services import tasks as task_service
from app.services.projects import ProjectContext

router = APIRouter(prefix="/projects/{project_id}/tasks", tags=["tasks"])

Project = Annotated[ProjectContext, Depends(get_project)]

_common = {
    403: {"description": "NOT_PROJECT_MEMBER 또는 FORBIDDEN(권한 없음)"},
    404: {"description": "PROJECT_NOT_FOUND / TASK_NOT_FOUND"},
}


@router.get("", response_model=list[TaskSummary], summary="작업 목록 (달력·목록 탭)", responses=_common)
def list_tasks(
    ctx: Project,
    db: DbSession,
    date_from: Annotated[date | None, Query(alias="from", description="보이는 기간 첫날 (YYYY-MM-DD)")] = None,
    date_to: Annotated[date | None, Query(alias="to", description="보이는 기간 마지막 날 (YYYY-MM-DD)")] = None,
) -> list[TaskSummary]:
    tasks = task_service.list_tasks(db, ctx, date_from=date_from, date_to=date_to)
    return task_view.summaries(db, tasks)


@router.post("", response_model=TaskDetail, status_code=status.HTTP_201_CREATED, summary="작업 추가", responses=_common)
def create_task(body: TaskCreate, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.create_task(db, ctx, body)
    return task_view.detail(db, ctx, task)


@router.get("/{task_id}", response_model=TaskDetail, summary="작업 페이지 (정보·본문·링크·내 권한)", responses=_common)
def read_task(task_id: int, ctx: Project, db: DbSession) -> TaskDetail:
    return task_view.detail(db, ctx, task_service.get_task(db, ctx, task_id))


@router.patch(
    "/{task_id}",
    response_model=TaskDetail,
    summary="작업 수정 (바꿀 칸만 보내기, 마감은 조장만)",
    responses=_common,
)
def update_task(task_id: int, body: TaskUpdate, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.update_task(db, ctx, task_id, body)
    return task_view.detail(db, ctx, task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="작업 삭제 (조장·만든 사람, 기록은 남김)",
    responses=_common,
)
def delete_task(task_id: int, ctx: Project, db: DbSession) -> None:
    task_service.delete_task(db, ctx, task_id)


@router.put(
    "/{task_id}/page",
    response_model=PageSaveResult,
    summary="본문 저장 (마크다운, 자동 저장용)",
    responses={**_common, 409: {"description": "VERSION_CONFLICT: 그사이 다른 사람이 저장함"}},
)
def save_page(task_id: int, body: PageSave, ctx: Project, db: DbSession) -> PageSaveResult:
    page, task = task_service.save_page(db, ctx, task_id, content=body.content, base_version=body.base_version)
    return PageSaveResult(page=task_view.page_out(page, db=db), status=task.status)


@router.get("/{task_id}/page/revisions", response_model=list[PageRevisionSummary],
            summary="본문 버전 목록 (최신부터, 최근 활동 '버전 보기')", responses=_common)
def list_page_revisions(task_id: int, ctx: Project, db: DbSession,
                        limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[PageRevisionSummary]:
    return [PageRevisionSummary(**r) for r in task_service.page_revisions(db, ctx, task_id, limit=limit)]


@router.get("/{task_id}/page/revisions/{revision_id}", response_model=PageRevisionOut,
            summary="그 버전의 본문 전체 (직전 본문과 함께)",
            responses={**_common, 404: {"description": "TASK_NOT_FOUND · REVISION_NOT_FOUND"}})
def get_page_revision(task_id: int, revision_id: int, ctx: Project, db: DbSession) -> PageRevisionOut:
    return PageRevisionOut(**task_service.page_revision(db, ctx, task_id, revision_id))


@router.post("/{task_id}/links", response_model=LinkOut, status_code=status.HTTP_201_CREATED, summary="링크 붙이기", responses=_common)
def add_link(task_id: int, body: LinkCreate, ctx: Project, db: DbSession) -> LinkOut:
    link = task_service.add_link(db, ctx, task_id, url=body.url, title=body.title)
    return task_view.link_out(db, link)


@router.delete(
    "/{task_id}/links/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="링크 지우기",
    responses={**_common, 404: {"description": "LINK_NOT_FOUND 등"}},
)
def delete_link(task_id: int, link_id: int, ctx: Project, db: DbSession) -> None:
    task_service.delete_link(db, ctx, task_id, link_id)


@router.post(
    "/{task_id}/submit",
    response_model=TaskDetail,
    summary="완료하기 (그 순간 본문을 제출본으로 복사, 마감 후면 지각)",
    responses={
        **_common,
        400: {"description": "NO_CONTENT: 본문·링크가 없음"},
        409: {"description": "ALREADY_SUBMITTED: 이미 제출됨"},
    },
)
def submit_task(task_id: int, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.submit_task(db, ctx, task_id)
    return task_view.detail(db, ctx, task)


@router.put(
    "/{task_id}/criteria-checks/{index}",
    response_model=TaskDetail,
    summary="완료 조건 직접 체크·해제 (담당자. 제출 뒤면 체크로 상태가 바뀜)",
    responses={
        **_common,
        404: {"description": "CRITERION_NOT_FOUND: 그 번호의 조건이 없음"},
        409: {"description": "CRITERIA_CHANGED: 화면이 본 조건 문구와 지금 문구가 다름"},
    },
)
def set_criterion_check(task_id: int, index: int, body: CriterionCheckSave, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.set_criterion_check(db, ctx, task_id, index, criterion=body.criterion, checked=body.checked)
    return task_view.detail(db, ctx, task)


@router.post(
    "/{task_id}/finish-as-is",
    response_model=TaskDetail,
    summary="이대로 마치기 (보완 필요 → 제출됨(일부 미충족))",
    responses={**_common, 409: {"description": "NOT_NEEDS_REVISION: 보완 필요 상태가 아님"}},
)
def finish_as_is(task_id: int, ctx: Project, db: DbSession) -> TaskDetail:
    task = task_service.finish_as_is(db, ctx, task_id)
    return task_view.detail(db, ctx, task)


@router.post(
    "/{task_id}/ai-check",
    response_model=AiCheckOut,
    summary="AI로 미리 확인 (지금 본문으로, 상태는 그대로)",
    responses={
        **_common,
        400: {"description": "AI_CHECK_UNAVAILABLE: 글 형태 아님, 완료 조건 없음, 동의 안 함, 본문 없음, AI 꺼짐"},
        429: {"description": "AI_LIMIT_REACHED: 오늘 이 작업의 AI 확인 횟수를 다 씀"},
    },
)
def ai_check(task_id: int, ctx: Project, db: DbSession) -> AiCheckOut:
    ev = task_service.ai_preview(db, ctx, task_id)
    task = task_service.get_task(db, ctx, task_id)
    return task_view.evaluation_out(db, task, ev)


_comment_errors = {**_common, 404: {"description": "TASK_NOT_FOUND / COMMENT_NOT_FOUND"}}


@router.get(
    "/{task_id}/comments", response_model=list[CommentOut], summary="댓글 목록 (오래된 순)", responses=_comment_errors
)
def list_comments(task_id: int, ctx: Project, db: DbSession) -> list[CommentOut]:
    return comment_service.out(db, ctx, comment_service.list_comments(db, ctx, task_id))


@router.post(
    "/{task_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
    summary="댓글 쓰기 (멤버 누구나)",
    responses=_comment_errors,
)
def create_comment(task_id: int, body: CommentCreate, ctx: Project, db: DbSession) -> CommentOut:
    c = comment_service.create_comment(db, ctx, task_id, body.body)
    return comment_service.out(db, ctx, [c])[0]


@router.patch(
    "/{task_id}/comments/{comment_id}",
    response_model=CommentOut,
    summary="댓글 고치기 (쓴 사람만)",
    responses=_comment_errors,
)
def update_comment(task_id: int, comment_id: int, body: CommentUpdate, ctx: Project, db: DbSession) -> CommentOut:
    c = comment_service.update_comment(db, ctx, task_id, comment_id, body.body)
    return comment_service.out(db, ctx, [c])[0]


@router.delete(
    "/{task_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="댓글 지우기 (쓴 사람·조장, '삭제된 댓글'로 남음)",
    responses=_comment_errors,
)
def delete_comment(task_id: int, comment_id: int, ctx: Project, db: DbSession) -> None:
    comment_service.delete_comment(db, ctx, task_id, comment_id)


_file_errors = {
    **_common,
    400: {"description": "FILE_TYPE_NOT_ALLOWED, FILE_TYPE_MISMATCH, FILE_EMPTY, FILE_NAME_INVALID, TOO_MANY_ATTACHMENTS"},
    404: {"description": "TASK_NOT_FOUND / FILE_NOT_FOUND"},
    413: {"description": "FILE_TOO_LARGE (파일당 상한) / TEAM_STORAGE_FULL (팀 전체 상한)"},
}


@router.post(
    "/{task_id}/files",
    response_model=FileOut,
    status_code=status.HTTP_201_CREATED,
    summary="파일 올리기 (multipart/form-data, 칸 이름 file)",
    description="PPT·Word·PDF·텍스트는 내용을 읽어서 AI 완료 조건 확인에 함께 씁니다. "
    "사진·한글·엑셀·zip은 저장만 하고 AI는 아직 읽지 않아요.",
    responses=_file_errors,
)
def upload_file(task_id: int, ctx: Project, db: DbSession, file: UploadFile = File(...)) -> FileOut:
    att = file_service.upload_file(db, ctx, task_id, filename=file.filename, stream=file.file)
    return task_view.file_out(att, db=db)


@router.get(
    "/{task_id}/files/{file_id}/download",
    summary="파일 내려받기 (멤버 누구나)",
    response_class=FileResponse,
    responses=_file_errors,
)
def download_file(task_id: int, file_id: int, ctx: Project, db: DbSession) -> FileResponse:
    att = file_service.get_file(db, ctx, task_id, file_id)
    return FileResponse(
        get_storage().open_path(att.storage_key),
        media_type=att.mime_type or "application/octet-stream",
        filename=att.original_name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete(
    "/{task_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="파일 지우기 (본문 수정 권한, 기본은 담당자)",
    responses=_file_errors,
)
def delete_file(task_id: int, file_id: int, ctx: Project, db: DbSession) -> None:
    file_service.delete_file(db, ctx, task_id, file_id)



# ---------- AI 팀원 결과물 (11/17) ----------

def _deliverable_out(db, ctx, task_id: int, d) -> DeliverableOut:
    from app.models import User
    from app.services.ai_deliverable import FORMAT_NAME

    u = db.get(User, d.created_by)
    return DeliverableOut(
        id=d.id, format=FORMAT_NAME[d.format], version=d.version, content=d.content or {},
        sources=[DeliverableSource(**s) for s in d.source_keys], skipped=list(d.skipped or []),
        download_path=f"/projects/{ctx.team.id}/tasks/{task_id}/ai-deliverable/{d.id}/download",
        created_by=PersonRef(user_id=u.id, name=u.name, withdrawn=u.deleted_at is not None), created_at=d.created_at)


def _deliverable_state(db, ctx, task_id: int) -> DeliverableState:
    from app.services import ai_budget, ai_deliverable

    task, latest, attempts = ai_deliverable.latest(db, ctx, task_id)
    assignment = ai_deliverable.enrich(db, {task.id: task.ai_assignment})[task.id]
    order = {"REPORT": 0, "PPT": 1}
    return DeliverableState(task_id=task.id, status=task.status, assignment=assignment, attempts=attempts,
                            usage=ai_budget.usage(db, ctx.team.id), **ai_deliverable.progress(db, task.id),
                            latest=[_deliverable_out(db, ctx, task.id, d)
                                    for d in sorted(latest.values(), key=lambda d: order[d.format])])


_ai_errors = {400: {"description": "NOT_AI_TASK · AI_NO_SOURCES"}, 403: {"description": "AI_CONSENT_REQUIRED"},
              409: {"description": "AI_OUTPUT_RUNNING (이미 만드는 중)"},
              429: {"description": "AI_OUTPUT_DAILY_LIMIT (팀 하루 AI 사용량을 다 씀)"},
              404: {"description": "TASK_NOT_FOUND"}, 502: {"description": "AI_FAILED"}, 503: {"description": "AI_OFF"}}


@router.get("/{task_id}/ai-deliverable", response_model=DeliverableState,
            summary="AI 팀원 결과물 (형식마다 최신)", responses=_ai_errors)
def get_deliverable(task_id: int, ctx: Project, db: DbSession) -> DeliverableState:
    return _deliverable_state(db, ctx, task_id)


@router.post(
    "/{task_id}/ai-deliverable",
    response_model=DeliverableState,
    summary="AI 팀원에게 결과물 만들기 (보고서 취합본·PPT 발표 초안)",
    description="맡길 때 고른 작업·파일을 모아 AI가 보고서(제목·요약·절)나 발표 초안(슬라이드·요점·발표 대본)을 만들어요. "
    "내용마다 근거 자료 번호(sources)가 붙어요. 다시 누르면 새 버전. 담당자 모두가 동의한 작업, 동의한 사람이 올린 파일만 보내요 "
    "(나머지는 skipped). 팀원 누구나. 처음 만들면 작업이 '작성 중'이 돼요. "
    "11/20: 확인만 하고 바로 응답(running에 만드는 중인 형식) → 뒤에서 만듦. 화면은 running이 빌 때까지 GET으로 다시 보기.",
    responses=_ai_errors,
)
def make_deliverable(task_id: int, body: DeliverableRequest, ctx: Project, user: CurrentUser,
                     db: DbSession, background: BackgroundTasks) -> DeliverableState:
    from app.services import ai_deliverable

    job = ai_deliverable.start(db, ctx, user, task_id, body.formats)
    background.add_task(ai_deliverable.run, job)  # 응답을 먼저 돌려주고 뒤에서 만듦 (11/20 동민 #46)
    return _deliverable_state(db, ctx, task_id)


@router.post("/{task_id}/ai-deliverable/accept", response_model=DeliverableState,
             summary="팀원이 확인하고 [완료] (조장·맡긴 사람)",
             responses={**_ai_errors, 400: {"description": "AI_NOT_MADE (아직 안 만듦)"}})
def accept_deliverable(task_id: int, ctx: Project, db: DbSession) -> DeliverableState:
    from app.services import ai_deliverable

    ai_deliverable.accept(db, ctx, task_id)
    return _deliverable_state(db, ctx, task_id)


@router.get("/{task_id}/ai-deliverable/{deliverable_id}/download",
            summary="결과물 내려받기 (.docx · .pptx, PPT는 발표 노트에 대본·출처)",
            responses={404: {"description": "DELIVERABLE_NOT_FOUND"}})
def download_deliverable(task_id: int, deliverable_id: int, ctx: Project, db: DbSession) -> Response:
    from urllib.parse import quote

    from app.services import ai_deliverable

    data, filename, mime = ai_deliverable.to_file(db, ctx, task_id, deliverable_id)
    return Response(content=data, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}", "X-Content-Type-Options": "nosniff"})
