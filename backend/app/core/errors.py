"""API 에러 응답 형식.

모든 에러는 이 모양으로 응답합니다. 프론트는 code로 분기하고 message를 그대로 보여주면 됩니다.

    {"code": "EMAIL_TAKEN", "message": "이미 가입된 이메일이에요."}
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.errors")


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        headers: dict | None = None,
        errors: list[dict] | None = None,
    ):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers
        # 입력값 에러처럼 칸별 메시지가 있을 때: [{"field": "...", "message": "..."}]
        self.errors = errors


def field_error(field: str, message: str) -> AppError:
    """요청 형식은 맞지만 값이 규칙에 어긋날 때 (예: 시작일 > 마감일). 422 VALIDATION_ERROR와 같은 모양."""
    return AppError(422, "VALIDATION_ERROR", "입력값을 확인해 주세요.", errors=[{"field": field, "message": message}])


def forbidden(message: str) -> AppError:
    return AppError(403, "FORBIDDEN", message)


def unauthorized(message: str = "로그인이 필요해요.") -> AppError:
    return AppError(401, "UNAUTHORIZED", message, headers={"WWW-Authenticate": "Bearer"})


def _korean_message(err: dict) -> str:
    """Pydantic 검증 메시지를 화면에 그대로 보여줄 수 있는 한국어로 바꿉니다."""
    kind = err.get("type", "")
    field = str(err["loc"][-1]) if err.get("loc") else ""
    ctx = err.get("ctx") or {}
    if kind == "missing":
        return "필수 항목이에요."
    if field == "email" and kind == "value_error":
        return "이메일 형식이 올바르지 않아요."
    if kind == "value_error":
        # 우리가 직접 쓴 메시지는 "Value error, " 접두어만 떼고 그대로 씁니다.
        return str(err["msg"]).removeprefix("Value error, ")
    if kind == "string_too_short":
        return "필수 항목이에요." if ctx.get("min_length") == 1 else f"{ctx.get('min_length')}자 이상 입력해 주세요."
    if kind == "string_too_long":
        return f"{ctx.get('max_length')}자 이하로 입력해 주세요."
    if kind in ("string_type", "json_invalid", "model_attributes_type", "dict_type"):
        return "형식이 올바르지 않아요."
    return str(err["msg"])


def _field_name(loc: tuple) -> str:
    """("body", "due_date") → "due_date". 맨 앞의 위치 표시(body/query/path)만 떼고,
    댓글의 body처럼 칸 이름이 body인 경우는 남깁니다."""
    parts = list(loc)
    if parts and parts[0] in ("body", "query", "path", "header", "cookie"):
        parts = parts[1:]
    return ".".join(str(p) for p in parts)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        content: dict = {"code": exc.code, "message": exc.message}
        if exc.errors is not None:
            content["errors"] = exc.errors
        return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": _field_name(err["loc"]),
                "message": _korean_message(err),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "입력값을 확인해 주세요.",
                "errors": errors,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        known = {
            404: ("NOT_FOUND", "요청한 주소를 찾을 수 없어요."),
            405: ("METHOD_NOT_ALLOWED", "지원하지 않는 요청 방식이에요."),
        }
        code, message = known.get(exc.status_code, ("HTTP_ERROR", str(exc.detail)))
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": code, "message": message},
            headers=getattr(exc, "headers", None),
        )


class UnexpectedErrorMiddleware:
    """처리하지 못한 에러(DB 연결 끊김, 메일 발송 실패 등)도 {code, message} 형식으로 응답합니다.

    @app.exception_handler(Exception)로 잡으면 CORS 미들웨어 바깥에서 응답이 나가서
    CORS 헤더가 빠지고, 브라우저가 응답을 막아 프론트가 body.code를 읽지 못합니다.
    그래서 CORS 미들웨어 안쪽에서 잡도록 미들웨어로 둡니다 (main.py에서 CORS보다 먼저 추가).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            logger.exception("처리하지 못한 에러: %s %s", scope.get("method"), scope.get("path"))
            if response_started:
                # 응답을 이미 보내기 시작했으면 바꿀 수 없으니 그대로 올립니다.
                raise
            response = JSONResponse(
                status_code=500,
                content={"code": "INTERNAL_ERROR", "message": "잠시 후 다시 시도해 주세요."},
            )
            await response(scope, receive, send)
