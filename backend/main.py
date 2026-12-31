import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from ai_integration.service import AIService
from ai_integration.retrieval.matcher import HybridCaseIndex

from .config import Settings
from database import make_sessionmaker
from . import routes_admin, routes_auth, routes_cases


log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, llm=None) -> FastAPI:
    settings = settings or Settings()
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("Set JWT_SECRET to at least 32 characters")
    app = FastAPI(title="AI Investigative Assistant")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins.split(","),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = settings
    app.state.llm = llm or AIService(settings)
    app.state.sessions = make_sessionmaker(settings.database_url)
    folder = settings.index_dir + ("_offline" if getattr(app.state.llm, "uses_local_vectors", False) else "")
    app.state.index = HybridCaseIndex(folder, app.state.llm.embed)
    for router in (routes_auth.router, routes_cases.router, routes_admin.router):
        app.include_router(router)

    @app.exception_handler(SQLAlchemyError)
    def database_error(request, exc):
        log.error("Database error: %s", exc)
        return JSONResponse({"detail": "Database unavailable. Try again shortly."}, 503)

    @app.exception_handler(Exception)
    def unexpected(request, exc):
        log.error("Unexpected error", exc_info=exc)
        return JSONResponse({"detail": "Something went wrong on the server."}, 500)

    @app.get("/")
    def website():
        page = Path(__file__).parent.parent / "frontend" / "index.html"
        return FileResponse(page) if page.is_file() else HTMLResponse("<p>Frontend files are missing.</p>", 503)

    @app.get("/health")
    def health():
        index = app.state.index
        return {"status": "degraded" if index.error else "ok", "indexed_cases": len(index.cases), "error": index.error,
                "database": app.state.sessions.ready, "ai_mode": getattr(app.state.llm, "mode", "custom"),
                "ai_offline": getattr(app.state.llm, "uses_local_vectors", False)}

    return app
