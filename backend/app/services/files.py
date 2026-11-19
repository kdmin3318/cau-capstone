"""작업 첨부 파일 올리기·내려받기·지우기 (PRD US-17).

- 올리기·지우기 권한은 링크와 같음 (본문 수정 권한: 기본은 담당자)
- 내려받기는 프로젝트 멤버 누구나
- 파일만 있어도 마감 판정에서 "내용 있음"
- PPT·Word·PDF·텍스트는 글을 뽑아 AI 완료 조건 확인에 씀 (file_text.py)
- 지울 때: 제출본에 들어간 적 없는 파일은 디스크에서도 바로 지움.
  제출본에 들어간 파일은 제출 기록·재판정 때문에 남기되 팀 용량에서는 뺌
- 팀 용량은 삭제된 작업의 파일을 빼고 계산 (지울 수도 없는 파일이 용량을 막지 않게)
"""

import mimetypes
import os
import re
import unicodedata

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import now_utc
from app.models import Attachment, Submission, Task
from app.services import file_text, task_state
from app.services.projects import ProjectContext
from app.services.storage import get_storage
from app.services.tasks import MAX_LINKS_PER_TASK, _require_body_permission, get_task, lock_and_judge

# 확장자 → 파일 앞부분이 이렇게 시작해야 함 (이름만 바꾼 다른 파일 막기)
_ZIP = (b"PK\x03\x04",)
_MAGIC: dict[str, tuple[bytes, ...] | None] = {
    ".pptx": _ZIP,
    ".docx": _ZIP,
    ".xlsx": _ZIP,
    ".hwpx": _ZIP,
    ".zip": _ZIP,
    ".pdf": (b"%PDF",),
    ".hwp": (b"\xd0\xcf\x11\xe0",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF8",),
    ".webp": (b"RIFF",),
    ".txt": None,  # 글 파일: 대신 NUL 문자가 없는지 봄
    ".md": None,
}
ALLOWED_EXTS = tuple(_MAGIC)
_MIME_FALLBACK = {
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".hwp": "application/x-hwp",
    ".hwpx": "application/hwp+zip",
    ".md": "text/markdown",
}


def _clean_name(name: str | None) -> str:
    name = unicodedata.normalize("NFC", os.path.basename((name or "").replace("\\", "/"))).replace("\x00", "")
    name = re.sub(r"[\r\n\t]", " ", name).strip()
    if not name or name in (".", ".."):
        raise AppError(400, "FILE_NAME_INVALID", "파일 이름을 확인해 주세요.")
    if len(name) > 255:
        stem, ext = os.path.splitext(name)
        name = stem[: 255 - len(ext)] + ext
    return name


def _ext_of(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    if ext not in _MAGIC:
        allowed = ", ".join(e.lstrip(".") for e in ALLOWED_EXTS)
        raise AppError(400, "FILE_TYPE_NOT_ALLOWED", f"올릴 수 없는 형식이에요. 올릴 수 있는 형식: {allowed}")
    return ext


def _check_content(ext: str, data: bytes) -> None:
    magic = _MAGIC[ext]
    ok = (b"\x00" not in data[:8192]) if magic is None else data.startswith(magic)
    if ext == ".webp" and ok:
        ok = data[8:12] == b"WEBP"
    if not ok:
        raise AppError(400, "FILE_TYPE_MISMATCH", "파일 내용이 확장자와 맞지 않아요. 원래 형식으로 다시 저장해서 올려 주세요.")


def team_usage_bytes(db: Session, team_id: int) -> int:
    return db.scalar(
        select(func.coalesce(func.sum(Attachment.size_bytes), 0))
        .join(Task, Task.id == Attachment.task_id)
        .where(
            Task.team_id == team_id,
            Task.deleted_at.is_(None),
            Attachment.kind == "FILE",
            Attachment.deleted_at.is_(None),
        )
    )


def _lock_team_storage(db: Session, team_id: int) -> None:
    """같은 팀이 동시에 여러 작업에 올려도 용량 확인이 겹치지 않게 (트랜잭션 끝나면 풀림).
    파일 올리기에서만 쓰는 잠금이라 다른 잠금과 순서가 꼬이지 않음."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('team_storage'), :team_id)"), {"team_id": team_id})


def read_limited(stream, limit: int) -> bytes:
    """limit보다 크면 끝까지 읽지 않고 바로 거절."""
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "FILE_TOO_LARGE", f"파일은 {limit // (1024 * 1024)}MB까지 올릴 수 있어요.")
    return data


def upload_file(db: Session, ctx: ProjectContext, task_id: int, *, filename: str | None, stream) -> Attachment:
    s = get_settings()
    name = _clean_name(filename)
    ext = _ext_of(name)
    data = read_limited(stream, s.UPLOAD_MAX_MB * 1024 * 1024)
    if not data:
        raise AppError(400, "FILE_EMPTY", "빈 파일은 올릴 수 없어요.")
    _check_content(ext, data)
    # 글 뽑기는 오래 걸릴 수 있어서(큰 PDF) 작업을 잠그기 전에
    extracted = file_text.extract(ext, data)

    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 파일을 올릴 수 있어요.")
    if len(task_state.active_link_ids(db, task.id)) >= MAX_LINKS_PER_TASK:
        raise AppError(400, "TOO_MANY_ATTACHMENTS", f"링크·파일은 작업 하나에 {MAX_LINKS_PER_TASK}개까지 붙일 수 있어요.")
    _lock_team_storage(db, ctx.team.id)
    if team_usage_bytes(db, ctx.team.id) + len(data) > s.TEAM_STORAGE_MAX_MB * 1024 * 1024:
        raise AppError(413, "TEAM_STORAGE_FULL", f"팀 저장 공간({s.TEAM_STORAGE_MAX_MB}MB)이 가득 찼어요. 안 쓰는 파일을 지워 주세요.")

    storage = get_storage()
    key = storage.new_key(ext)
    storage.save(key, data)
    try:
        att = _save_record(db, ctx, task, now, name=name, ext=ext, key=key, size=len(data), extracted=extracted)
    except Exception:
        db.rollback()
        storage.delete(key)  # DB에 못 남겼으면 디스크에도 남기지 않음
        raise
    db.refresh(att)
    return att


def _save_record(db, ctx, task, now, *, name, ext, key, size, extracted) -> Attachment:
    att = Attachment(
        task_id=task.id,
        uploader_id=ctx.member.user_id,
        kind="FILE",
        original_name=name,
        storage_key=key,
        mime_type=mimetypes.guess_type(name)[0] or _MIME_FALLBACK.get(ext, "application/octet-stream"),
        size_bytes=size,
        extracted_text=extracted.text,
        extract_status=extracted.status,
        extract_note=extracted.note,
    )
    db.add(att)
    db.flush()
    task_state.after_content_change(db, task, actor_id=ctx.member.user_id, now=now)
    db.commit()
    return att


def _in_any_submission(db: Session, task_id: int, att_id: int) -> bool:
    return db.scalar(
        select(func.count())
        .select_from(Submission)
        .where(Submission.task_id == task_id, Submission.attachment_ids.any(att_id))
    ) > 0


def get_file(db: Session, ctx: ProjectContext, task_id: int, file_id: int) -> Attachment:
    get_task(db, ctx, task_id)
    att = db.scalar(
        select(Attachment).where(
            Attachment.id == file_id,
            Attachment.task_id == task_id,
            Attachment.kind == "FILE",
            Attachment.deleted_at.is_(None),
        )
    )
    if att is None:
        raise AppError(404, "FILE_NOT_FOUND", "파일을 찾을 수 없어요.")
    if not get_storage().exists(att.storage_key):
        raise AppError(404, "FILE_NOT_FOUND", "저장된 파일을 찾을 수 없어요. 다시 올려 주세요.")
    return att


def delete_file(db: Session, ctx: ProjectContext, task_id: int, file_id: int) -> None:
    now = now_utc()
    task = lock_and_judge(db, ctx, task_id, now)
    _require_body_permission(db, ctx, task, "담당자만 파일을 지울 수 있어요.")
    att = db.scalar(
        select(Attachment).where(
            Attachment.id == file_id, Attachment.task_id == task.id, Attachment.kind == "FILE", Attachment.deleted_at.is_(None)
        )
    )
    if att is None:
        raise AppError(404, "FILE_NOT_FOUND", "파일을 찾을 수 없어요.")
    att.deleted_at = now
    att.deleted_by = ctx.member.user_id
    remove_from_disk = not _in_any_submission(db, task.id, att.id)
    if remove_from_disk:
        att.extracted_text = None  # 다시 쓸 일이 없음
    db.flush()
    task_state.after_content_change(db, task, actor_id=ctx.member.user_id, now=now)
    db.commit()
    if remove_from_disk:
        get_storage().delete(att.storage_key)  # DB에 반영된 뒤에 지움 (반대 순서면 실패 시 파일만 사라짐)
