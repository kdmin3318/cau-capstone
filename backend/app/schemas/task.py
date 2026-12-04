from datetime import date, datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.schemas.common import RequestModel

DeliverableType = Literal["TEXT", "FILE", "LINK", "PHOTO"]

CRITERIA_MAX_ITEMS = 20
CRITERION_MAX_LENGTH = 200
BODY_MAX_LENGTH = 200_000
LINK_MAX_LENGTH = 2000


def _clean_title(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("작업명을 입력해 주세요.")
    return v


def _clean_criteria(v: list[str]) -> list[str]:
    items = [c.strip() for c in v if c and c.strip()]
    if len(items) > CRITERIA_MAX_ITEMS:
        raise ValueError(f"완료 조건은 {CRITERIA_MAX_ITEMS}개까지 적을 수 있어요.")
    if any(len(c) > CRITERION_MAX_LENGTH for c in items):
        raise ValueError(f"완료 조건 한 줄은 {CRITERION_MAX_LENGTH}자 이하로 적어 주세요.")
    return items


def _clean_assignees(v: list[int]) -> list[int]:
    return list(dict.fromkeys(v))  # 중복 제거, 순서 유지. 비었는지는 AI 팀원 작업인지 보고 판단


AiFormat = Literal["보고서", "PPT"]


class AiSourceIn(RequestModel):
    kind: Literal["TASK", "FILE"] = Field(description="TASK: 이 프로젝트 작업 · FILE: 첨부 파일 (pdf·docx·pptx·txt 등)")
    id: int


class AiAssignmentIn(RequestModel):
    """AI 팀원에게 맡기기 (11/17). AI 팀원은 혼자 맡음 (사람과 같이 못 고름)."""

    formats: list[AiFormat] = Field(min_length=1, max_length=2, description="만들 결과물: 보고서 취합본 · PPT 발표 초안")
    instructions: str = Field(default="", max_length=1000, description="AI 팀원에게 덧붙일 말")
    sources: list[AiSourceIn] = Field(min_length=1, max_length=30, description="합칠 작업·파일")

    @field_validator("formats")
    @classmethod
    def _formats(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class TaskCreate(RequestModel):
    title: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    # ai_assignment를 assignee_ids보다 먼저 둬야 담당자 검사에서 AI 팀원 작업인지 볼 수 있음
    ai_assignment: AiAssignmentIn | None = Field(default=None, description="AI 팀원에게 맡기기. 주면 assignee_ids는 비워야 함")
    assignee_ids: list[int] = Field(description="담당자 user_id 목록. 프로젝트 멤버, 1명 이상 (AI 팀원 작업이면 빈 배열)")
    start_date: date | None = Field(default=None, description="비우면 오늘 (한국 시간)")
    due_date: date = Field(description="마감 날짜. 그날 23:59:59 (한국 시간)으로 저장")
    deliverable_type: DeliverableType = "TEXT"
    completion_criteria: list[str] = Field(default_factory=list, description="한 줄에 하나. 빈 줄은 무시")
    phase_id: int | None = Field(default=None, description="속한 큰 단계 (GET /projects/{id}/phases)")

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return _clean_title(v)

    @field_validator("completion_criteria")
    @classmethod
    def _criteria(cls, v: list[str]) -> list[str]:
        return _clean_criteria(v)

    @field_validator("assignee_ids")
    @classmethod
    def _assignees(cls, v: list[int], info: ValidationInfo) -> list[int]:
        ids = _clean_assignees(v)
        ai = info.data.get("ai_assignment") is not None
        if ai and ids:
            raise ValueError("AI 팀원은 혼자 맡아요. 사람 담당자와 같이 고를 수 없어요.")
        if not ai and not ids:
            raise ValueError("담당자를 1명 이상 골라 주세요.")
        return ids

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None


class TaskUpdate(RequestModel):
    """바꿀 칸만 보냅니다. 보내지 않은 칸은 그대로."""

    title: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    assignee_ids: list[int] | None = None
    start_date: date | None = None
    due_date: date | None = Field(default=None, description="조장만 바꿀 수 있음")
    deliverable_type: DeliverableType | None = None
    completion_criteria: list[str] | None = None
    phase_id: int | None = Field(default=None, description="큰 단계 바꾸기. null이면 단계에서 빼기")
    ai_assignment: AiAssignmentIn | None = Field(default=None, description="AI 팀원 작업의 결과물·자료 바꾸기 (AI 팀원 작업만)")

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str | None:
        if v is None:
            raise ValueError("작업명을 비울 수 없어요.")
        return _clean_title(v)

    @field_validator("description")
    @classmethod
    def _description(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None

    @field_validator("assignee_ids")
    @classmethod
    def _assignees(cls, v: list[int] | None) -> list[int]:
        if v is None:
            raise ValueError("담당자를 1명 이상 골라 주세요.")
        return _clean_assignees(v)

    @field_validator("start_date", "due_date", "deliverable_type")
    @classmethod
    def _not_null(cls, v):
        if v is None:
            raise ValueError("비울 수 없어요.")
        return v

    @field_validator("completion_criteria")
    @classmethod
    def _criteria(cls, v: list[str] | None) -> list[str]:
        return _clean_criteria(v or [])


class PersonRef(BaseModel):
    user_id: int
    name: str
    withdrawn: bool = Field(False, description="탈퇴한 계정. 같은 이메일로 다시 가입한 새 계정과 이름이 같을 수 있어서 \"(탈퇴)\"로 구분")


class Permissions(BaseModel):
    can_edit: bool = Field(description="작업명·담당자·기간 등 수정 (조장, 만든 사람, 담당자)")
    can_edit_due: bool = Field(description="마감 수정 (조장만)")
    can_delete: bool = Field(description="삭제 (조장, 만든 사람)")
    can_edit_body: bool = Field(description="본문·링크 수정 (TASK_BODY_EDITORS 설정에 따라 담당자만 또는 멤버 누구나)")
    can_submit: bool = Field(description="완료하기 (본문 수정 권한과 같음)")


class TaskSummary(BaseModel):
    id: int
    title: str
    status: str = Field(description="NOT_STARTED, DRAFTING, SUBMITTED, MISSED (P0-b에서 상태 추가)")
    flags: list[str] = Field(description="켜져 있는 표시. 예: ['LATE']")
    start_date: date
    due_date: date = Field(description="마감 날짜 (한국 시간)")
    due_at: datetime = Field(description="실제 마감 시각 (그날 23:59:59 한국 시간)")
    assignees: list[PersonRef]
    unassigned: bool = Field(False, description="담당 미정 (사람 담당자도 AI 팀원도 없음, 11/21) → 카드에 '담당 미정' 표시를 눈에 띄게. "
                             "마감 판정·알림에서 빠지고 조장 띠에 '담당자 없음'으로 떠요")
    created_by: PersonRef
    deliverable_type: str
    last_submitted_at: datetime | None
    comment_count: int = Field(0, description="삭제되지 않은 댓글 수")
    phase_id: int | None = Field(None, description="속한 큰 단계")
    ai_assignment: dict | None = Field(
        None, description="AI 팀원 작업이면 {formats, instructions, sources:[{kind, id, title, confirmed, owner}]}. "
        "confirmed: 그 작업이 완료됨 (파일은 항상 true)")


class PageOut(BaseModel):
    content: str = Field(description="마크다운 본문")
    version: int = Field(description="저장할 때마다 1씩 증가. 저장 요청의 base_version으로 보내면 덮어쓰기를 막음")
    last_saved_at: datetime | None
    last_edited_by: PersonRef | None


class LinkOut(BaseModel):
    id: int
    url: str
    title: str | None
    created_by: PersonRef
    created_at: datetime


class FileOut(BaseModel):
    id: int
    name: str = Field(description="올린 파일 이름")
    size_bytes: int
    mime_type: str
    readable: bool = Field(description="AI가 내용을 읽을 수 있는지 (PPT·Word·PDF·텍스트에서 글을 뽑았으면 true)")
    read_note: str | None = Field(description="못 읽었을 때 이유. 화면에 작게 표시")
    created_by: PersonRef
    created_at: datetime


class AiItemOut(BaseModel):
    index: int
    criterion: str = Field(description="완료 조건 문구")
    verdict: str = Field(description="MET(충족) / NOT_MET(미충족) / UNDETERMINED(판단 불가)")
    quote: str | None = Field(description="충족 근거로 AI가 인용한 원문")
    quote_verified: bool = Field(description="인용이 원문에 실제로 있는지 서버가 확인한 결과")
    feedback: str | None = Field(description="빠진 부분 설명 (미충족·판단 불가일 때)")


class AiCheckOut(BaseModel):
    id: int
    purpose: str = Field(description="JUDGE(완료하기 판정, 상태가 바뀜) / PREVIEW(미리 확인, 상태 그대로)")
    status: str = Field(description="PENDING(확인 중) / DONE / FAILED(실패, 판정이면 나중에 다시 시도)")
    result: str | None = Field(description="ALL_MET(모두 충족) / PARTIAL(일부 부족) / UNVERIFIABLE(판단 불가)")
    items: list[AiItemOut]
    criteria_changed: bool = Field(description="확인한 뒤 완료 조건이 바뀌었으면 true (다시 확인 필요)")
    requested_at: datetime
    completed_at: datetime | None


class CriterionCheckOut(BaseModel):
    index: int
    criterion: str = Field(description="완료 조건 문구")
    checked: bool = Field(description="체크박스에 보여 줄 값")
    state: str = Field(description="CHECKED(체크됨) / FAILED(안 됨: 사람이 풀었거나 AI 미충족) / UNKNOWN(AI 판단 불가·확인 전)")
    source: str | None = Field(description="MANUAL(사람이 직접) / AI(최근 AI 확인) / null(아직 아무도)")


class CriterionCheckSave(RequestModel):
    criterion: str = Field(description="화면에 보이던 조건 문구. 그사이 바뀌었으면 409 CRITERIA_CHANGED")
    checked: bool


class AiAvailability(BaseModel):
    available: bool = Field(description="지금 'AI로 미리 확인'을 누를 수 있는지 (권한과 별개)")
    reason: str | None = Field(
        description="못 하는 이유 코드: AI_OFF, NO_CRITERIA, NO_CONSENT, NO_TEXT, DAILY_LIMIT"
    )
    message: str | None = Field(description="화면에 그대로 보여 줄 이유 문구")
    used_today: int = Field(description="오늘 이 작업에서 AI를 부른 횟수")
    daily_limit: int


class TaskDetail(TaskSummary):
    description: str | None
    completion_criteria: list[str]
    page: PageOut
    links: list[LinkOut]
    files: list[FileOut] = Field(default_factory=list, description="첨부 파일 (올린 순)")
    permissions: Permissions
    judged_at: datetime | None = Field(description="마감 판정이 끝난 시각. null이면 아직 판정 전")
    ai: AiAvailability
    ai_check: AiCheckOut | None = Field(
        description="가장 최근 AI 확인 결과 ('완료까지'). 담당자에게만 보이고 다른 사람에겐 null"
    )
    criteria_checks: list[CriterionCheckOut] | None = Field(
        default=None,
        description="완료 조건 체크 (사람이 고친 것 + 최근 AI 충족). AI 결과가 섞여 있어 담당자에게만, 다른 사람에겐 null",
    )
    created_at: datetime
    updated_at: datetime


class PageSave(RequestModel):
    content: str = Field(max_length=BODY_MAX_LENGTH, description="마크다운 본문 전체")
    base_version: int | None = Field(
        default=None,
        description="불러올 때의 page.version. 보내면 그사이 다른 사람이 저장했을 때 409 VERSION_CONFLICT",
    )


class PageSaveResult(BaseModel):
    page: PageOut
    status: str


class LinkCreate(RequestModel):
    url: str = Field(max_length=LINK_MAX_LENGTH)
    title: str | None = Field(default=None, max_length=255)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        parsed = urlparse(v)
        # javascript: 같은 주소로 다른 사람 화면에서 코드가 실행되지 않도록 http(s)만 허용
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("http:// 또는 https://로 시작하는 주소를 넣어 주세요.")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str | None:
        return (v.strip() or None) if v is not None else None


COMMENT_MAX_LENGTH = 2000


def _clean_comment(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("댓글 내용을 입력해 주세요.")
    if len(v) > COMMENT_MAX_LENGTH:
        raise ValueError(f"댓글은 {COMMENT_MAX_LENGTH}자까지 쓸 수 있어요.")
    return v


class CommentCreate(RequestModel):
    # 아주 긴 글은 검사 함수까지 가기 전에 스키마 단계에서 바로 거절
    body: str = Field(max_length=COMMENT_MAX_LENGTH, description="댓글 내용 (1~2000자, 앞뒤 공백은 지움)")

    @field_validator("body")
    @classmethod
    def _body(cls, v: str) -> str:
        return _clean_comment(v)


class CommentUpdate(CommentCreate):
    pass


class CommentOut(BaseModel):
    id: int
    author: PersonRef
    body: str | None = Field(description="댓글 내용. 삭제된 댓글이면 null")
    deleted: bool = Field(description="true면 화면에 '삭제된 댓글'로 표시")
    created_at: datetime
    edited_at: datetime | None = Field(description="고친 시각. 있으면 '(수정됨)' 표시")
    can_edit: bool = Field(description="내가 고칠 수 있는지 (쓴 사람만)")
    can_delete: bool = Field(description="내가 지울 수 있는지 (쓴 사람, 조장)")


class PageRevisionSummary(BaseModel):
    """본문 버전 (11/17). 같은 사람이 10분 안에 이어서 저장한 건 한 버전."""

    id: int
    version: int = Field(description="이 버전을 마지막으로 저장했을 때의 본문 version")
    summary: str = Field(description="'3줄 추가, 1줄 지움'")
    edited_by: PersonRef
    started_at: datetime
    saved_at: datetime


class PageRevisionOut(PageRevisionSummary):
    content: str = Field(description="이 버전의 본문")
    previous: str = Field(description="이 버전 직전 본문 (바뀐 곳 표시용)")


# ---------- AI 팀원 결과물 (11/17) ----------

class DeliverableRequest(RequestModel):
    formats: list[AiFormat] | None = Field(default=None, description="만들 형식. 비우면 맡길 때 고른 형식 전부")


class DeliverableSource(BaseModel):
    key: str = Field(description="S1, S2 … (내용의 sources가 이 번호)")
    kind: str
    id: int
    title: str


class DeliverableOut(BaseModel):
    id: int
    format: Literal["보고서", "PPT"]
    version: int = Field(description="다시 만들면 1씩 올라감")
    content: dict = Field(description="보고서 {title, summary, sections:[{heading, body, sources}]} · "
                          "PPT {title, slides:[{title, bullets, note, sources}]}. sources는 S1 같은 자료 번호")
    sources: list[DeliverableSource]
    skipped: list[dict] = Field(description="못 넣거나 줄인 자료 {kind, id, title, reason}. reason: NO_CONSENT·DELETED·"
                                "TRIMMED(길어서 앞부분만 보냄: sent_chars·total_chars 같이 옴)")
    download_path: str = Field(description="GET 하면 .docx·.pptx (로그인 토큰 필요)")
    created_by: PersonRef
    created_at: datetime


class DeliverableState(BaseModel):
    task_id: int
    status: str = Field(description="작업 상태: NOT_STARTED(아직 안 만듦) · DRAFTING(초안 있음) · COMPLETED(팀원이 확인하고 완료)")
    assignment: dict = Field(description="{formats, instructions, sources:[{kind, id, title, confirmed, owner}]}")
    latest: list[DeliverableOut] = Field(description="형식마다 최신 결과물")
    attempts: int = Field(description="만든 횟수 (실패·만드는 중 포함)")
    running: list[dict] = Field(default_factory=list, description="지금 만드는 중 [{format, version, started_at, expected_seconds}] "
                                "(11/20: 뒤에서 만듦). 비어 있지 않으면 몇 초마다 GET으로 다시 보기. 그동안 다른 화면 써도 돼요")
    failed: list[dict] = Field(default_factory=list, description="형식마다 마지막 시도가 실패했으면 [{format, version, message}]")
    usage: dict = Field(default_factory=dict, description="팀 오늘 AI 사용량 {used_tokens, limit_tokens, percent, by_feature}. "
                        "모든 AI 기능 공용 (11/20 동민). 화면에는 사용량 막대로")
