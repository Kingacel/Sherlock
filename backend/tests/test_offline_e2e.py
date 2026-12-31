import fitz
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.security import hash_password
from database import User


def test_offline_flow(tmp_path):
    app = create_app(Settings(jwt_secret="x" * 40, ai_mode="offline", database_url=f"sqlite:///{tmp_path}/t.db",
                              upload_dir=str(tmp_path / "up"), index_dir=str(tmp_path / "idx")))
    with app.state.sessions() as db:
        db.add(User(badge_number="A", password_hash=hash_password("pw"), role="admin"))
        db.commit()
    client = TestClient(app)
    token = client.post("/api/v1/auth/login", json={"badge_number": "A", "password": "pw"}).json()["access_token"]
    head = {"Authorization": f"Bearer {token}"}
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Burglary: the shutter lock was cut with a gas cutter.")
    case = client.post("/api/v1/cases/scan", headers=head, files={"file": ("f.pdf", doc.tobytes())}).json()
    url = f"/api/v1/cases/{case['investigation_id']}"
    client.patch(f"{url}/facts", headers=head, json=case["extracted_json"])
    result = client.post(f"{url}/analyze", headers=head, json={})
    assert result.status_code == 200 and result.json()["report"]["markdown"].startswith("OFFLINE")
