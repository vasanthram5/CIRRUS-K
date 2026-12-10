import os
import shutil

os.environ["CIRRUS_DATABASE_URL"] = "sqlite://"
os.environ["CIRRUS_ARTIFACT_DIR"] = ".test-artifacts"
os.environ["CIRRUS_API_TOKEN"] = ""
os.environ["CIRRUS_AUTO_WORKERS"] = "0"

import pytest

from app.database.session import Base, SessionLocal, engine


@pytest.fixture(autouse=True)
def reset_state():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree(".test-artifacts", ignore_errors=True)
    yield
    Base.metadata.drop_all(bind=engine)
    shutil.rmtree(".test-artifacts", ignore_errors=True)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
