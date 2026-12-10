from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def _engine():
    url = get_settings().database_url
    options = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url in {"sqlite://", "sqlite:///:memory:"}:
        return create_engine(url, connect_args=options, poolclass=StaticPool, pool_pre_ping=True)
    return create_engine(url, connect_args=options, pool_pre_ping=True)


engine = _engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    from app.models import (
        LicensePool,
        entities,  # noqa: F401
    )

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        for name, capacity in get_settings().license_pools.items():
            pool = session.get(LicensePool, name)
            if pool is None:
                session.add(LicensePool(name=name, capacity=capacity))
            else:
                pool.capacity = capacity
        session.commit()


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
