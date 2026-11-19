"""작업 댓글 (설계서 3.14).

- 보기·쓰기: 프로젝트 멤버 누구나 (담당이 아니어도. 화면 흐름 3)
- 고치기: 쓴 사람만 / 지우기: 쓴 사람, 조장
- 지워도 행은 남기고 deleted_at만 채움 → 화면에 '삭제된 댓글'
"""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, forbidden
from app.models import TaskComment, User
from app.schemas.task import CommentOut, PersonRef
from app.services.projects import ProjectContext
from app.services.tasks import get_task


def _get(db: Session, task_id: int, comment_id: int) -> TaskComment:
    c = db.scalar(
        select(TaskComment).where(TaskComment.id == comment_id, TaskComment.task_id == task_id).with_for_update()
    )
    if c is None or c.deleted_at is not None:
        raise AppError(404, "COMMENT_NOT_FOUND", "댓글을 찾을 수 없어요.")
    return c


def out(db: Session, ctx: ProjectContext, comments: list[TaskComment]) -> list[CommentOut]:
    ids = {c.author_id for c in comments}
    names = {uid: (name, gone) for uid, name, gone in db.execute(select(User.id, User.name, User.deleted_at.is_not(None)).where(User.id.in_(ids)))} if ids else {}
    me = ctx.member.user_id
    return [
        CommentOut(
            id=c.id,
            author=PersonRef(user_id=c.author_id, name=names[c.author_id][0], withdrawn=names[c.author_id][1]),
            body=None if c.deleted_at else c.body,
            deleted=c.deleted_at is not None,
            created_at=c.created_at,
            edited_at=c.edited_at,
            can_edit=c.deleted_at is None and c.author_id == me,
            can_delete=c.deleted_at is None and (c.author_id == me or ctx.is_leader),
        )
        for c in comments
    ]


def list_comments(db: Session, ctx: ProjectContext, task_id: int) -> list[TaskComment]:
    get_task(db, ctx, task_id)
    return list(
        db.scalars(select(TaskComment).where(TaskComment.task_id == task_id).order_by(TaskComment.created_at, TaskComment.id))
    )


def create_comment(db: Session, ctx: ProjectContext, task_id: int, body: str) -> TaskComment:
    # 작업 행을 잠가서, 조장이 같은 순간 작업을 지우면 그 삭제가 끝난 뒤 404로 막힘
    get_task(db, ctx, task_id, lock=True)
    c = TaskComment(task_id=task_id, author_id=ctx.member.user_id, body=body)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def update_comment(db: Session, ctx: ProjectContext, task_id: int, comment_id: int, body: str) -> TaskComment:
    get_task(db, ctx, task_id)
    c = _get(db, task_id, comment_id)
    if c.author_id != ctx.member.user_id:
        raise forbidden("댓글은 쓴 사람만 고칠 수 있어요.")
    if body != c.body:
        c.body = body
        c.edited_at = func.now()  # created_at과 같은 DB 시계 (앱·DB 서버 시계가 달라도 순서가 꼬이지 않게)
    db.commit()
    db.refresh(c)
    return c


def delete_comment(db: Session, ctx: ProjectContext, task_id: int, comment_id: int) -> None:
    get_task(db, ctx, task_id)
    c = _get(db, task_id, comment_id)
    if c.author_id != ctx.member.user_id and not ctx.is_leader:
        raise forbidden("댓글은 쓴 사람이나 조장만 지울 수 있어요.")
    c.deleted_at = func.now()
    c.deleted_by = ctx.member.user_id
    db.commit()


def counts(db: Session, task_ids: list[int]) -> dict[int, int]:
    out_: dict[int, int] = defaultdict(int)
    if task_ids:
        for tid, n in db.execute(
            select(TaskComment.task_id, func.count())
            .where(TaskComment.task_id.in_(task_ids), TaskComment.deleted_at.is_(None))
            .group_by(TaskComment.task_id)
        ):
            out_[tid] = n
    return out_
