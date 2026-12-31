from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from matching_model.llm import GeminiLLM
from retrieval.matcher import HybridCaseIndex

from .config import Settings
from .database import make_sessionmaker
from . import routes_admin, routes_auth, routes_cases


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
    app.state.llm = llm or GeminiLLM(settings)
    app.state.sessions = make_sessionmaker(settings.database_url)
    app.state.index = HybridCaseIndex(settings.index_dir, app.state.llm.embed)
    for router in (routes_auth.router, routes_cases.router, routes_admin.router):
        app.include_router(router)

    @app.get("/")
    def website():
        return FileResponse(Path(__file__).parent / "web" / "index.html")

    @app.get("/health")
    def health():
        index = app.state.index
        return {"status": "degraded" if index.error else "ok", "indexed_cases": len(index.cases), "error": index.error}

    return app
