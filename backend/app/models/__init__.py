"""Alembic이 모든 모델을 찾을 수 있도록 여기서 한 번에 불러옵니다."""

from app.models.ai_call import AiCall
from app.models.llm import LlmEvaluation, LlmEvaluationItem
from app.models.assistant import AssistantMessage
from app.models.notification import AttentionDismissal, Notification
from app.models.password_reset_token import PasswordResetToken
from app.models.project import Team, TeamMember
from app.models.memory import MemoryRevision, TeamMemory
from app.models.plan import AiDeliverable, PlanDraft, ProjectPhase
from app.models.record import RecordTask, TeamRecord
from app.models.task import (
    Attachment,
    Submission,
    Task,
    TaskAssignee,
    TaskComment,
    TaskEditLog,
    TaskFlag,
    TaskPage,
    TaskPageRevision,
    TaskStatusLog,
)
from app.models.user import EmailVerificationCode, User

__all__ = [
    "AiDeliverable",
    "AiCall",
    "AssistantMessage",
    "AttentionDismissal",
    "Notification",
    "User",
    "EmailVerificationCode",
    "PasswordResetToken",
    "Team",
    "TeamRecord",
    "TeamMemory",
    "MemoryRevision",
    "PlanDraft",
    "ProjectPhase",
    "RecordTask",
    "TeamMember",
    "Task",
    "TaskAssignee",
    "TaskPage",
    "TaskPageRevision",
    "Attachment",
    "Submission",
    "TaskStatusLog",
    "TaskFlag",
    "TaskEditLog",
    "TaskComment",
    "LlmEvaluation",
    "LlmEvaluationItem",
]
