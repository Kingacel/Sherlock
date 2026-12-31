import fitz
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from database import User
from backend.main import create_app
from backend.security import hash_password
from schemas import Extraction

TEXT = "The shutter lock was cut with a gas cutter."


def make_case(text="shop burglary using gas cutter", solved=False, missing=()):
    return Extraction.model_validate({
        "timeline": [{"step": 1, "event": "lock cut", "source_quote": TEXT}],
        "gap_check": {"missing_critical_fields": list(missing)},
        "historical_resolution": {"breakthrough_resolution": "tool trace"} if solved else None,
        "retrieval_fields": {"bm25_keywords": ["gas cutter"], "sanitized_matching_text": text},
    })


class FakeLLM:
    def __init__(self):
        self.missing, self.solved = [], False

    def extract(self, pdf):
        return make_case(solved=self.solved, missing=self.missing)

    def questions(self, missing):
        return ["How was entry made?"]

    def merge(self, case, qa):
        return Extraction.model_validate(case)

    def analyze(self, case, matches):
        return "report"

    def embed(self, text):
        vec = np.zeros(16, dtype="float32")
        for word in text.split():
            vec[sum(word.encode()) % 16] += 1
        return vec


@pytest.fixture
def pdf():
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), TEXT)
    return doc.tobytes()


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def client(tmp_path, llm):
    settings = Settings(
        jwt_secret="test-secret-" * 4,
        database_url=f"sqlite:///{tmp_path}/t.db",
        upload_dir=str(tmp_path / "up"),
        index_dir=str(tmp_path / "idx"),
    )
    app = create_app(settings, llm)
    with app.state.sessions() as db:
        for badge, role in [("INV1", "investigator"), ("INV2", "investigator"), ("ADM", "admin")]:
            db.add(User(badge_number=badge, password_hash=hash_password("pw"), role=role))
        db.commit()
    return TestClient(app)


@pytest.fixture
def login(client):
    def _login(badge="INV1"):
        res = client.post("/api/v1/auth/login", json={"badge_number": badge, "password": "pw"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    return _login
