"""API 에러 응답 형식.

모든 에러는 이 모양으로 응답합니다. 프론트는 code로 분기하고 message를 그대로 보여주면 됩니다.

    {"code": "EMAIL_TAKEN", "message": "이미 가입된 이메일이에요."}
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, headers: dict | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = headers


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


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(p) for p in err["loc"] if p != "body"),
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
