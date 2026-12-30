from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings
from .database import make_sessionmaker
from .routers import admin, auth, cases
from .services.llm import GeminiLLM
from .services.matcher import HybridCaseIndex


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
    for router in (auth.router, cases.router, admin.router):
        app.include_router(router)

    @app.get("/health")
    def health():
        return {"status": "ok", "indexed_cases": len(app.state.index.cases)}

    return app
