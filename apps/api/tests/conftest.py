import pytest
from fastapi.testclient import TestClient

from app.db.session import clear_database_caches
from app.main import app


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def reset_database_caches():
    clear_database_caches()
    yield
    clear_database_caches()
