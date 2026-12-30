def scan(client, headers, pdf):
    return client.post("/api/v1/cases/scan", headers=headers, files={"file": ("fir.pdf", pdf)})


def test_auth_required_and_bad_password(client):
    assert client.get("/api/v1/cases/x").status_code == 401
    bad = {"badge_number": "INV1", "password": "no"}
    assert client.post("/api/v1/auth/login", json=bad).status_code == 401


def test_full_flow_is_gated(client, login, llm, pdf):
    llm.missing = ["entry_exit_method"]
    headers = login()
    case = scan(client, headers, pdf).json()
    url = f"/api/v1/cases/{case['investigation_id']}"
    assert case["status"] == "AWAITING_CLARIFICATION"
    assert client.post(f"{url}/analyze", headers=headers, json={}).status_code == 409
    answers = {"answers": [{"qa_id": 1, "answer_text": "rear door"}]}
    res = client.post(f"{url}/phase1-reply", headers=headers, json=answers)
    assert res.json()["status"] == "READY_FOR_ANALYSIS"
    res = client.post(f"{url}/analyze", headers=headers, json={"top_k": 3})
    assert res.json()["report"]["markdown"] == "report"


def test_unconfirmed_case_needs_review(client, login, pdf):
    headers = login()
    case = scan(client, headers, pdf).json()
    url = f"/api/v1/cases/{case['investigation_id']}"
    assert client.post(f"{url}/analyze", headers=headers, json={}).status_code == 409
    res = client.patch(f"{url}/facts", headers=headers, json=case["extracted_json"])
    assert res.json()["status"] == "READY_FOR_ANALYSIS"


def test_other_investigator_cannot_read(client, login, pdf):
    case_id = scan(client, login(), pdf).json()["investigation_id"]
    assert client.get(f"/api/v1/cases/{case_id}", headers=login("INV2")).status_code == 404


def test_bad_upload(client, login):
    assert scan(client, login(), b"junk").status_code == 415


def test_ingest_is_admin_only(client, login, llm, pdf):
    llm.solved = True
    files = [("files", ("a.pdf", pdf))]
    url = "/api/v1/admin/historical/ingest"
    assert client.post(url, headers=login(), files=files).status_code == 403
    assert client.post(url, headers=login("ADM"), files=files).json() == {"ingested": 1, "total": 1}
