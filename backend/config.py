import os
from dataclasses import dataclass, field


def env(name, default=""):
    return field(default_factory=lambda: os.getenv(name, default))


@dataclass
class Settings:
    jwt_secret: str = env("JWT_SECRET")
    database_url: str = env("DATABASE_URL", "sqlite:///./app.db")
    upload_dir: str = env("UPLOAD_DIR", "./uploads")
    index_dir: str = env("INDEX_DIR", "./case_index_store")
    extract_model: str = env("EXTRACT_MODEL", "gemini-helium")
    reason_model: str = env("REASON_MODEL", "gemini-4-carbon")
    embed_model: str = env("EMBED_MODEL", "gemini-embedding-2")
    cors_origins: str = env("CORS_ORIGINS", "http://localhost:5173")
    ai_mode: str = env("AI_MODE", "auto")
    max_upload_bytes: int = 20 * 1024 * 1024
