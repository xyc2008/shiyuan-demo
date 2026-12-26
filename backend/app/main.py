from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, adjustments, asr, assets, attempts, decisions, health, plans, users, wishes, works
from .config import BASE_DIR, get_settings
from .db import engine
from .errors import ApiError
from .models import Base

WEB_DIR = BASE_DIR / "web"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    get_settings().upload_dir.mkdir(parents=True, exist_ok=True)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().app_name, version="0.1.0-demo", lifespan=lifespan)

    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "填写的内容不合要求，请检查后重试"}},
        )

    app.include_router(health.router)
    app.include_router(users.router)
    app.include_router(wishes.router)
    app.include_router(plans.router)
    app.include_router(attempts.router)
    app.include_router(decisions.router)
    app.include_router(adjustments.router)
    app.include_router(works.router)
    app.include_router(assets.router)
    app.include_router(asr.router)
    app.include_router(admin.router)

    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        return RedirectResponse(url="/demo/")

    if WEB_DIR.is_dir():
        app.mount("/demo", StaticFiles(directory=Path(WEB_DIR), html=True), name="demo")
    admin_dir = WEB_DIR / "admin"
    if admin_dir.is_dir():
        app.mount("/admin", StaticFiles(directory=Path(admin_dir), html=True), name="admin")

    return app


app = create_app()
