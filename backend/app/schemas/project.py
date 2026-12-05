from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel


def _strip_or_none(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


class ProjectCreate(RequestModel):
    name: str = Field(min_length=1, max_length=60, description="프로젝트 이름 (60자 이하)")
    description: str | None = Field(default=None, max_length=300, description="소개 (300자 이하, 선택)")

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("프로젝트 이름을 입력해 주세요.")
        return v

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        return _strip_or_none(v)


class JoinRequest(RequestModel):
    invite_code: str = Field(min_length=1, max_length=20, description="초대 코드 8자리 (대소문자·공백 무시)")


class MemberOut(BaseModel):
    user_id: int
    name: str
    role: str = Field(description="LEADER(조장) 또는 MEMBER(팀원)")
    contact_hours: str | None = Field(default=None, description="연락 가능 시간 (프로필에 적은 값)")
    bio: str | None = Field(default=None, description="한 줄 소개 (프로필에 적은 값)")


class Progress(BaseModel):
    done: int = Field(description="완료·제출됨·제출됨(일부 미충족) 작업 수")
    total: int = Field(description="전체 작업 수 (삭제된 작업 제외)")
    percent: int = Field(description="0~100, 작업이 없으면 0")


class ProjectSummary(BaseModel):
    id: int
    name: str
    description: str | None
    my_role: str = Field(description="LEADER 또는 MEMBER")
    member_count: int
    created_at: datetime


class ProjectDetail(ProjectSummary):
    invite_code: str | None = Field(description="조장에게만 보임. 팀원이면 null")
    members: list[MemberOut]
    progress: Progress


class JoinResponse(BaseModel):
    project: ProjectSummary
    joined: bool = Field(description="이번에 새로 들어왔으면 true, 이미 멤버였으면 false")


class ProjectUpdate(RequestModel):
    """바꿀 칸만 보내기. 소개는 빈 문자열을 보내면 지워짐."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("프로젝트 이름을 입력해 주세요.")
        return v

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        return v.strip() if v is not None else v


class ProjectDeleteRequest(RequestModel):
    confirm_name: str = Field(min_length=1, max_length=60, description="실수 방지: 프로젝트 이름을 그대로 입력")


class InviteCodeOut(BaseModel):
    invite_code: str


class LeaderTransferRequest(RequestModel):
    user_id: int = Field(description="새 조장이 될 팀원의 user_id")


class MemberRemoved(BaseModel):
    released_task_count: int = Field(description="그 팀원이 맡던 끝나지 않은 작업 중 담당에서 빠진 수. 담당자가 비면 다시 지정해 주세요")


class PersonBrief(BaseModel):
    user_id: int
    name: str
    # 탈퇴한 계정 (11/16 회의: 같은 이메일로 다시 가입하면 예전 계정과 새 계정이 같은 이름으로 둘 다 보임).
    # 예전 기록의 작성자는 예전 계정 그대로라 화면에서 "(탈퇴)"로 구분해 주세요
    withdrawn: bool = False

    @classmethod
    def of(cls, user) -> "PersonBrief":
        return cls(user_id=user.id, name=user.name, withdrawn=user.deleted_at is not None)


class TaskBrief(BaseModel):
    id: int
    title: str
    deleted: bool = Field(description="지운 작업이면 true (링크 걸지 않기)")


class TeamFileOut(BaseModel):
    id: int
    task: TaskBrief
    name: str
    size_bytes: int
    mime_type: str
    readable: bool = Field(description="AI가 내용을 읽을 수 있는 파일인지")
    created_by: PersonBrief
    created_at: datetime
    download_path: str = Field(description="내려받기 주소 (/api 뒤). 로그인 토큰을 붙여서 요청")


class ActivityOut(BaseModel):
    type: str = Field(
        description="TASK_CREATED · STATUS_CHANGED · TASK_EDITED · TASK_DELETED · BODY_EDITED · "
        "COMMENT_ADDED · COMMENT_EDITED · COMMENT_DELETED · FILE_UPLOADED · FILE_DELETED · LINK_ADDED · LINK_DELETED · "
        "MEMBER_JOINED · MEMBER_LEFT"
    )
    at: datetime
    actor: PersonBrief | None = Field(description="한 사람. 마감 자동 판정처럼 시스템이 했으면 null")
    task: TaskBrief | None
    detail: dict = Field(
        description="STATUS_CHANGED: {from,to,reason} · "
        "TASK_EDITED: {field, key, from, to} (ASSIGNEES면 from_people·to_people 이름까지, DUE_AT은 한국 날짜. "
        "key가 criteria_check면 완료 조건 직접 체크: from/to = {index, criterion, checked, source}) · "
        "BODY_EDITED: {revision_id, version, summary} → 본문 버전 보기 · "
        "COMMENT_ADDED: {comment_id, preview, deleted} · COMMENT_EDITED: {comment_id, preview} · COMMENT_DELETED: {comment_id} · "
        "FILE_UPLOADED: {name, file_id} · FILE_DELETED: {name} · LINK_ADDED: {url, title} · LINK_DELETED: {url}"
    )
