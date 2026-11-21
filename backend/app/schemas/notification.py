from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import RequestModel
from app.schemas.project import PersonBrief, TaskBrief


class ProjectBrief(BaseModel):
    id: int
    name: str


class NotificationOut(BaseModel):
    id: int
    type: str = Field(
        description="CHECKIN(중간 점검) · MISSED(미제출) · LEADER_ALERT(24시간 응답 없음, 조장에게) · "
        "HELP_REQUESTED · EXTENSION_REQUESTED(조장에게) · REASSIGNED(새로 맡음) · REASSIGNED_AWAY(담당 바뀜) · "
        "UNASSIGNED(팀원이 나가거나 탈퇴해서 담당자 없음, 조장에게) · ASSIGNED(남이 나를 담당으로 정함, 여러 작업은 하나로) · "
        "ASSIGNEE_REMOVED(담당에서 빠짐) · EXTENSION_APPROVED(조장이 연장 요청 승인)"
    )
    message: str
    project: ProjectBrief
    task: TaskBrief | None
    actor: PersonBrief | None = Field(description="알림을 일으킨 사람. 시스템(마감 판정 등)이면 null")
    can_respond: bool = Field(description="true면 진행 중·도움 요청·연장 요청 버튼 보여 주기")
    options: list[str] = Field(default_factory=list, description="보여 줄 버튼 (11/21). 팀원: IN_PROGRESS·HELP·EXTEND. "
                               "조장이 담당이면 IN_PROGRESS·EXTEND만, 이때 EXTEND는 '마감 바꾸기'(요청 없이 바로 바뀜)")
    task_ids: list[int] = Field(default_factory=list, description="ASSIGNED·ASSIGNEE_REMOVED에서 묶인 작업들 (task는 첫 작업)")
    response: str | None = Field(description="IN_PROGRESS · HELP · EXTEND (답했으면)")
    requested_due_date: date | None
    responded_at: datetime | None
    read: bool
    created_at: datetime
    link_path: str | None = Field(description="눌렀을 때 갈 화면 (프론트 주소). 예: /projects/1/tasks/3")


class UnreadCount(BaseModel):
    unread: int


class RespondRequest(RequestModel):
    response: Literal["IN_PROGRESS", "HELP", "EXTEND"]
    note: str | None = Field(default=None, max_length=300, description="조장에게 남길 말 (선택)")
    requested_due_date: date | None = Field(default=None, description="EXTEND일 때 원하는 마감일 (지금 마감보다 뒤)")

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        v = v.strip() if v else v
        return v or None


class ReassignRequest(RequestModel):
    from_user_id: int = Field(description="담당에서 빠질 사람")
    to_user_id: int = Field(description="새로 맡을 팀원")


class AttentionOut(BaseModel):
    kind: str = Field(description="NO_RESPONSE(24시간 응답 없음) · HELP_REQUESTED · EXTENSION_REQUESTED · NO_ASSIGNEE(담당자 없음)")
    task: TaskBrief
    user: PersonBrief | None = Field(description="그 담당자. NO_ASSIGNEE면 마지막 담당자(없으면 null)")
    since: datetime
    key: str = Field(description="'확인했어요'에 보내는 값 (POST .../attention/dismiss). 모든 항목에 있음")
    flag_id: int | None = Field(description="NO_RESPONSE·HELP_REQUESTED의 표시 id (예전 dismiss 주소용)")
    requested_due_date: date | None
    note: str | None


class DismissRequest(RequestModel):
    key: str = Field(min_length=1, max_length=80, description="attention 항목의 key")
