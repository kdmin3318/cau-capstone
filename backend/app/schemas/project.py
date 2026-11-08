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
