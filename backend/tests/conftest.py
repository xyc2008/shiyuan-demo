from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP_DIR = Path(tempfile.mkdtemp(prefix="shiyuan-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}"
os.environ["DEMO_MODE"] = "false"
os.environ["LLM_ENABLED"] = "false"
os.environ["LLM_API_KEY"] = ""
os.environ["SECRET_KEY"] = "test-secret"
os.environ["UPLOAD_DIR"] = (_TMP_DIR / "uploads").as_posix()
os.environ["ASR_ENABLED"] = "false"
os.environ["ASR_PROVIDER"] = "disabled"
os.environ["ASR_API_KEY"] = ""
os.environ["ADMIN_TOKEN"] = "test-admin-token"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed import seed_tasks  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _database():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_tasks(db)
    yield
    engine.dispose()
    shutil.rmtree(_TMP_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clear_llm_cache():
    from app.services import llm as llm_module

    llm_module.clear_llm_cache()
    yield
    llm_module.clear_llm_cache()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth(client):
    response = client.post("/api/v1/users/anonymous")
    assert response.status_code == 201
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
