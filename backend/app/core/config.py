"""환경 변수 설정.

레포 루트의 .env를 먼저 읽고, backend/.env가 있으면 그 값으로 덮어씁니다.
값 목록은 레포 루트의 .env.example에 있습니다.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEV_SECRET_KEY = "dev-only-secret-key-do-not-use-in-production-0000"
REPO_ROOT = BACKEND_DIR.parent


def normalize_database_url(url: str) -> str:
    """postgres:// 나 postgresql:// 로 적어도 psycopg 드라이버를 쓰도록 맞춥니다.

    Render 같은 호스팅은 postgres:// 형식으로 주소를 줘서 그대로 붙여 넣어도 되게 합니다.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # .env에 DATABASE_URL= 처럼 값을 비워 두면 기본값을 씁니다.
        env_ignore_empty=True,
    )

    # local: 내 컴퓨터, production: 배포 서버.
    # 기본값이 없어서 꼭 적어야 하고, 오타(prod, Production 등)면 서버가 뜨지 않습니다.
    # local이 아니면 SECRET_KEY를 새로 만들어 넣어야 서버가 뜹니다.
    APP_ENV: Literal["local", "production"]

    DATABASE_URL: str = "postgresql+psycopg://capstone:capstone@localhost:5432/capstone_dev"
    # 로그인 토큰 서명 키. 배포 때는 아래 명령으로 만든 값을 넣습니다.
    #   python -c "import secrets; print(secrets.token_urlsafe(48))"
    SECRET_KEY: str = DEV_SECRET_KEY

    # 로그인 토큰 유효 시간 (분). 기본 24시간
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    # 비밀번호 재설정 링크 유효 시간 (분)
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    # 같은 이메일로 재설정 메일을 다시 보낼 수 있는 간격 (초)
    PASSWORD_RESET_RESEND_SECONDS: int = 60

    # 이메일 인증: 가입하면 6자리 코드를 메일로 보내고, 인증 전에는 프로젝트를 만들거나 참여할 수 없음
    # false면 인증 없이 바로 쓸 수 있음 (메일 설정 전 임시용)
    REQUIRE_EMAIL_VERIFICATION: bool = True
    EMAIL_VERIFY_EXPIRE_MINUTES: int = 30
    EMAIL_VERIFY_RESEND_SECONDS: int = 60
    EMAIL_VERIFY_MAX_ATTEMPTS: int = 5

    # 로그인 실패 제한: 같은 계정에 LOGIN_MAX_FAILURES번 틀리면 LOGIN_LOCK_MINUTES분 동안 로그인 막기
    LOGIN_MAX_FAILURES: int = 5
    LOGIN_LOCK_MINUTES: int = 10

    # 재설정 링크가 가리킬 프론트 주소, CORS 허용 주소 (쉼표로 여러 개)
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173"

    # 메일 발송 방식. console: 서버 로그에 출력 (내 컴퓨터용), smtp: 실제 발송
    EMAIL_BACKEND: Literal["console", "smtp"] = "console"
    # smtp일 때 필요. Gmail 예: smtp.gmail.com / 587 / 팀 Gmail 주소 / 앱 비밀번호 16자리
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    # 보내는 사람. 예: "팀플 도구 <teamplay.retriever@gmail.com>". 비우면 SMTP_USERNAME
    SMTP_FROM: str = ""
    # 587 포트는 STARTTLS, 465 포트는 SSL. 465를 쓰면 SMTP_USE_SSL=true
    SMTP_USE_SSL: bool = False
    SMTP_TIMEOUT_SECONDS: int = 10

    # 마감 자동 판정을 몇 초마다 돌릴지. 테스트에서는 꺼 둡니다.
    SCHEDULER_ENABLED: bool = True
    JUDGE_INTERVAL_SECONDS: int = 60

    # 작업 본문을 고치고 완료하기를 누를 수 있는 사람 (회의에서 택1)
    #   assignees: 그 작업 담당자만 / members: 프로젝트 멤버 누구나
    TASK_BODY_EDITORS: Literal["assignees", "members"] = "assignees"

    # AI 완료 조건 확인 (US-08). 제공사·모델은 아직 미정이라 바꿔 끼울 수 있게 둡니다.
    #   off: AI 확인 안 함 (완료하기 → 제출됨)
    #   fake: 키 없이 쓰는 개발용 가짜 AI (조건 단어가 본문에 있으면 충족)
    #   anthropic: Claude API / openai: OpenAI 또는 OpenAI 호환 API (LLM_BASE_URL로 다른 회사도 가능)
    #   gemini: Google Gemini API (응답 JSON 모양을 스키마로 강제)
    LLM_PROVIDER: Literal["off", "fake", "anthropic", "openai", "gemini"] = "off"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    # openai 호환 API 주소. 비우면 https://api.openai.com/v1
    LLM_BASE_URL: str = ""
    # gemini만. 답하기 전에 "생각"하는 정도. 낮을수록 빠르고 쌈. 비우면 모델 기본값
    # minimal을 지원하는 모델: gemini-3.5-flash-lite 등 (모델마다 다름, Gemini 2.5는 비워 두기)
    LLM_THINKING_LEVEL: Literal["", "minimal", "low", "medium", "high"] = ""
    # 이 시간 안에 답이 없으면 일단 "제출됨"으로 두고 나중에 다시 확인 (PRD: 10초 목표)
    LLM_TIMEOUT_SECONDS: int = 10
    # 기능별 기다리는 시간 (11/17). 판정은 위 10초 그대로 (늦으면 '제출됨'으로 두고 1분 주기가 다시 판정).
    # 채팅·조건 추천은 사람이 화면에서 기다려서 중간, 기억 반영·계획·결과물은 보내는 글이 길어서 길게
    LLM_TIMEOUT_CHAT_SECONDS: int = 20
    LLM_TIMEOUT_LONG_SECONDS: int = 40
    # 작업 하나당 하루(한국 시간) 실제 AI 호출 횟수 상한. 같은 내용 재확인은 세지 않음
    LLM_DAILY_LIMIT_PER_TASK: int = 10
    # 실패한 판정을 다시 시도하는 최대 횟수
    LLM_MAX_ATTEMPTS: int = 3
    # AI 호출 기록(ai_calls)의 비용 계산용 단가: 100만 토큰당 달러. 0이면 비용은 비워 두고 토큰만 기록
    # 출력 단가는 Gemini '생각' 토큰에도 같이 매김 (Gemini 요금 방식)
    LLM_PRICE_INPUT_PER_MTOK: float = 0.0
    LLM_PRICE_OUTPUT_PER_MTOK: float = 0.0
    # AI 팀원 질문: 한 사람이 한 프로젝트에 하루(한국 시간) 물어볼 수 있는 횟수
    ASSISTANT_DAILY_LIMIT: int = 30
    # 완료 조건 추천·점검 ('AI 팀원에게 받기'): 한 사람이 한 프로젝트에 하루 몇 번
    CRITERIA_DAILY_LIMIT: int = 50
    # AI 팀원 결과물(보고서·PPT): 한 팀이 하루(한국 시간) AI에 보낼 수 있는 입력 토큰 (11/20 동민 #46: 횟수 대신 토큰)
    # 자료가 꽉 찬 결과물 한 번이 약 4만 토큰이라 40만이면 하루 10번 안팎. 화면에는 '오늘 약 N번 남음'으로 보여 줌
    AI_OUTPUT_DAILY_TOKENS: int = 400_000

    # 첨부 파일 저장 폴더 (내 컴퓨터용). 비우면 backend/uploads. 배포 때는 외부 저장소로 바꿀 예정
    UPLOAD_DIR: str = ""
    # 파일 하나 최대 크기, 팀 하나가 쓸 수 있는 전체 용량 (MB)
    UPLOAD_MAX_MB: int = 20
    TEAM_STORAGE_MAX_MB: int = 500

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        return normalize_database_url(v)

    @model_validator(mode="after")
    def _check_secret(self) -> "Settings":
        # production만 검사하면 값이 조금 달라도 개발용 키로 뜨므로, local이 아니면 모두 검사합니다.
        if self.APP_ENV != "local" and (
            self.SECRET_KEY == DEV_SECRET_KEY or len(self.SECRET_KEY) < 32
        ):
            raise ValueError("배포 환경에서는 32자 이상의 SECRET_KEY를 새로 만들어 넣어야 해요.")
        return self

    @model_validator(mode="after")
    def _check_smtp(self) -> "Settings":
        if self.EMAIL_BACKEND == "smtp" and not (self.SMTP_HOST and (self.SMTP_FROM or self.SMTP_USERNAME)):
            raise ValueError("EMAIL_BACKEND=smtp이면 SMTP_HOST와 SMTP_FROM(또는 SMTP_USERNAME)을 적어야 해요.")
        return self

    @model_validator(mode="after")
    def _check_llm(self) -> "Settings":
        if self.LLM_PROVIDER in ("anthropic", "openai", "gemini") and not (self.LLM_API_KEY and self.LLM_MODEL):
            raise ValueError(f"LLM_PROVIDER={self.LLM_PROVIDER}이면 LLM_API_KEY와 LLM_MODEL을 적어야 해요.")
        return self

    @property
    def upload_dir(self) -> Path:
        return Path(self.UPLOAD_DIR) if self.UPLOAD_DIR else BACKEND_DIR / "uploads"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as e:
        raise RuntimeError(
            "설정 오류: 레포 루트의 .env를 확인해 주세요. "
            "APP_ENV는 local 또는 production 중 하나로 꼭 적어야 해요 "
            "(.env.example을 다시 복사하면 APP_ENV=local이 들어 있어요).\n" + str(e)
        ) from e
