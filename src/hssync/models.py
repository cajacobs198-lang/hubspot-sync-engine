from datetime import datetime
from sqlalchemy import String, DateTime, JSON, Integer, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .config import settings


class Base(DeclarativeBase):
    pass


class SourceCompany(Base):
    __tablename__ = "source_companies"
    domain: Mapped[str] = mapped_column(String(256), primary_key=True)
    properties: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class FieldClock(Base):
    """Event time of a field, independent of when this worker wrote the row."""
    __tablename__ = "field_clocks"
    domain: Mapped[str] = mapped_column(String(256), primary_key=True)
    field: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[object] = mapped_column(JSON)
    changed_at: Mapped[datetime] = mapped_column(DateTime)


class DedupeState(Base):
    __tablename__ = "dedupe_state"
    object_key: Mapped[str] = mapped_column(String(512), primary_key=True)
    last_hash: Mapped[str] = mapped_column(String(64))
    last_synced_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    object_key: Mapped[str] = mapped_column(String(512), index=True)
    field: Mapped[str] = mapped_column(String(128))
    policy: Mapped[str] = mapped_column(String(32))
    chosen: Mapped[str | None] = mapped_column(String(4096))
    overwrote: Mapped[str | None] = mapped_column(String(4096))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


_engine = None
_Session = None


def session_factory():
    global _engine, _Session
    if _engine is None:
        _engine = create_engine(settings().database_url, future=True)
        Base.metadata.create_all(_engine)
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _Session
