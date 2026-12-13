import pytest
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    app = create_app(Settings(_env_file=None, environment="test", database_url=None))
    with TestClient(app) as test_client:
        yield test_client
