"""FastAPI application factory and the ASGI app used by uvicorn."""

import uuid
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.cards.router import router as cards_router
from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, create_session_factory
from app.core.errors import register_error_handlers
from app.core.logging_setup import configure_logging, request_id_var
from app.customers.router import router as customers_router
from app.replacements.router import router as replacements_router

STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Lumen Bank (fictional)", version="0.1.0")
    app.state.settings = settings
    app.state.engine = create_db_engine(settings.database_url)
    app.state.session_factory = create_session_factory(app.state.engine)

    @app.middleware("http")
    async def add_request_id(request: Request, call_next) -> Response:
        request_id = uuid.uuid4().hex
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id
        return response

    register_error_handlers(app)
    app.include_router(customers_router)
    app.include_router(cards_router)
    app.include_router(replacements_router)

    # Pages are served by explicit routes rather than a catch-all mount so that
    # unknown API paths and wrong methods still produce the standard JSON errors.
    @app.get("/", include_in_schema=False)
    def dashboard_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/cards.html", include_in_schema=False)
    def card_details_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "cards.html")

    @app.get("/replace-card.html", include_in_schema=False)
    def replace_card_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "replace-card.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
