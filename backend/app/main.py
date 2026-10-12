"""FastAPI 앱 시작점. 실행: uvicorn app.main:app --reload (backend/ 폴더에서)."""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import UnexpectedErrorMiddleware, register_error_handlers
from app.services.judgment import judgment_loop

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버가 켜질 때 마감 자동 판정을 시작하고, 꺼질 때 멈춥니다."""
    settings = get_settings()
    loop_task = None
    if settings.SCHEDULER_ENABLED:
        loop_task = asyncio.create_task(judgment_loop(settings.JUDGE_INTERVAL_SECONDS))
    yield
    if loop_task is not None:
        loop_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await loop_task


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="팀플 잠수 예방 협업 도구 API",
        version="0.1.0",
        description="캡스톤디자인(1) 팀 리트리버. 에러는 모두 {code, message} 형식입니다.",
        lifespan=lifespan,
    )
    # 나중에 추가한 미들웨어가 바깥쪽입니다. 에러 응답에도 CORS 헤더가 붙도록 CORS를 바깥에 둡니다.
    app.add_middleware(UnexpectedErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
