import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import models  # noqa: F401, E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.routes.chat import get_llm_dependency  # noqa: E402
from app.services.vector_store import VectorStore  # noqa: E402


class FakeTokenizer:
    """Simple whitespace tokenizer so chunking tests run deterministically offline."""

    def encode(self, text: str, add_special_tokens: bool = False) -> list[str]:
        return text.split()


class FakeLLMClient:
    """Mock LLM implementing the LLMClient protocol."""

    def __init__(self, response_text: str) -> None:
        self.response_text = response_text
        self.calls: list[tuple[str, str]] = []

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.response_text


@pytest.fixture
def fake_tokenizer() -> FakeTokenizer:
    return FakeTokenizer()


@pytest.fixture
def temp_vector_store(tmp_path: Path) -> VectorStore:
    return VectorStore(
        persist_dir=tmp_path / "chroma_test",
        collection_name="test_chunks",
    )


@pytest.fixture
def test_db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def fake_llm() -> FakeLLMClient:
    return FakeLLMClient(
        "The contract renews annually [1] with a 30-day notice period [2] [6]."
    )


@pytest.fixture
def client(
    test_db_session: Session,
    fake_llm: FakeLLMClient,
    temp_vector_store: VectorStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    # Point settings-based storage, DB lifespan engine, and vector store to isolated temp paths.
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr("app.main.engine", test_db_session.get_bind())
    monkeypatch.setattr("app.routes.documents.get_vector_store", lambda: temp_vector_store)
    monkeypatch.setattr("app.services.retrieval.get_vector_store", lambda: temp_vector_store)

    def _override_get_db() -> Generator[Session, None, None]:
        yield test_db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_llm_dependency] = lambda: fake_llm

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
