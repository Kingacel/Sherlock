from datetime import datetime, timezone

import logging

from sqlalchemy import JSON, ForeignKey, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    badge_number: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="investigator")


class Investigation(Base):
    __tablename__ = "investigations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    file_path: Mapped[str] = mapped_column(String(255))
    raw_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30))
    extracted: Mapped[dict] = mapped_column(JSON)
    qa: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict | None] = mapped_column(JSON, default=None)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(255))
    at: Mapped[datetime] = mapped_column(default=now)


def ensure_schema(engine) -> bool:
    """Create missing tables and add missing columns. Never drops or rewrites data."""
    try:
        Base.metadata.create_all(engine)
        with engine.begin() as con:
            for table in Base.metadata.sorted_tables:
                have = {c["name"] for c in inspect(con).get_columns(table.name)}
                for col in table.columns:
                    if col.name not in have and not col.primary_key:
                        kind = col.type.compile(engine.dialect)
                        con.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {kind}"))
        return True
    except Exception:
        logging.getLogger(__name__).exception("Database not ready")
        return False


def make_sessionmaker(url: str):
    engine = create_engine(url, pool_pre_ping=True)
    sessions = sessionmaker(engine)
    sessions.ready = ensure_schema(engine)
    sessions.engine = engine
    return sessions
