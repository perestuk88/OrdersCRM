# conftest.py — общая подготовка для всех тестов.
# Тесты работают с отдельной временной базой и НЕ трогают твою настоящую.
import os
import tempfile

import pytest

_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"
os.environ["ADMIN_LOGIN"] = "admin"
os.environ["ADMIN_PASSWORD"] = "secret"
os.environ["SECRET_KEY"] = "test-key"
os.environ["API_TOKEN"] = "test-token"
os.environ["AI_API_KEY"] = "fake"

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

import main  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    """Перед каждым тестом — пустая база."""
    SQLModel.metadata.drop_all(main.engine)
    SQLModel.metadata.create_all(main.engine)
    yield


@pytest.fixture
def client():
    """Клиент без входа — как чужой человек."""
    return TestClient(main.app)


@pytest.fixture
def admin():
    """Клиент, уже вошедший в панель."""
    c = TestClient(main.app)
    r = c.post("/login", data={"login": "admin", "password": "secret"}, follow_redirects=False)
    assert r.status_code == 303
    return c


@pytest.fixture
def api():
    """Клиент для API с ключом в заголовке."""
    return TestClient(main.app, headers={"X-API-Key": "test-token"})


@pytest.fixture
def session():
    with Session(main.engine) as s:
        yield s
