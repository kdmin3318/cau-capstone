from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import DbSession, get_project
from app.schemas.task import (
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
