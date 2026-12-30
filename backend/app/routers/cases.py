import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile

from ..auth import audit, current_user, get_db
from ..database import Investigation
from ..schemas import Analyze, Extraction, Reply
from ..services.intake import to_pdf, verify

router = APIRouter(prefix="/api/v1/cases")


def read_upload(file: UploadFile, limit: int) -> bytes:
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File too large")
    return data


def owned(case_id: str, db=Depends(get_db), user=Depends(current_user)):
    case = db.get(Investigation, case_id)
    if not case or (case.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Case not found")
    return case, db, user


def view(case: Investigation) -> dict:
    return {
        "investigation_id": case.id,
        "status": case.status,
        "extracted_json": case.extracted,
        "questions": case.qa,
        "report": case.report,
    }


@router.post("/scan", status_code=201)
def scan(file: UploadFile, request: Request, db=Depends(get_db), user=Depends(current_user)):
    state = request.app.state
    data = read_upload(file, state.settings.max_upload_bytes)
    try:
        pdf, text = to_pdf(data)
    except ValueError as exc:
        raise HTTPException(415, str(exc)) from exc
    extracted = verify(state.llm.extract(pdf), text)
    missing = extracted.gap_check.missing_critical_fields
    questions = state.llm.questions(missing) if missing else []
    case_id = str(uuid.uuid4())
    path = Path(state.settings.upload_dir) / f"{case_id}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf)
    case = Investigation(
        id=case_id,
        user_id=user.id,
        file_path=str(path),
        raw_text=text,
        status="AWAITING_CLARIFICATION" if questions else "EXTRACTED",
        extracted=extracted.model_dump(),
        qa=[{"qa_id": i, "question_text": q, "answer_text": None} for i, q in enumerate(questions, 1)],
    )
    db.add(case)
    audit(db, user, "scan", case_id)
    db.commit()
    return view(case)


@router.get("/{case_id}")
def get_case(found=Depends(owned)):
    case, db, user = found
    audit(db, user, "view", case.id)
    db.commit()
    return view(case)


@router.patch("/{case_id}/facts")
def confirm_facts(body: Extraction, request: Request, found=Depends(owned)):
    case, db, user = found
    case.extracted = verify(body, case.raw_text).model_dump()
    pending = any(q["answer_text"] is None for q in case.qa)
    case.status = "AWAITING_CLARIFICATION" if pending else "READY_FOR_ANALYSIS"
    case.report = None
    audit(db, user, "edit_facts", case.id)
    db.commit()
    return view(case)


@router.post("/{case_id}/phase1-reply")
def reply(body: Reply, request: Request, found=Depends(owned)):
    case, db, user = found
    if case.status != "AWAITING_CLARIFICATION":
        raise HTTPException(409, "Case is not awaiting clarification")
    answers = {a.qa_id: a.answer_text for a in body.answers}
    if set(answers) - {q["qa_id"] for q in case.qa}:
        raise HTTPException(422, "Unknown qa_id")
    case.qa = [{**q, "answer_text": answers.get(q["qa_id"], q["answer_text"])} for q in case.qa]
    if all(q["answer_text"] for q in case.qa):
        merged = request.app.state.llm.merge(case.extracted, case.qa)
        case.extracted = verify(merged, case.raw_text).model_dump()
        case.status = "READY_FOR_ANALYSIS"
    audit(db, user, "phase1_reply", case.id)
    db.commit()
    return view(case)


@router.post("/{case_id}/analyze")
def analyze(body: Analyze, request: Request, found=Depends(owned)):
    case, db, user = found
    if case.status not in ("READY_FOR_ANALYSIS", "ANALYZED"):
        raise HTTPException(409, "Confirm facts and answer questions first")
    state = request.app.state
    fields = case.extracted["retrieval_fields"]
    matches = state.index.search(fields["bm25_keywords"], fields["sanitized_matching_text"], body.top_k)
    # Send only what is needed: no document metadata or verbatim quotes from past cases.
    safe = [
        {**m, "case": {k: m["case"][k] for k in ("classification", "retrieval_fields", "historical_resolution")}}
        for m in matches
    ]
    case.report = {"matches": safe, "markdown": state.llm.analyze(case.extracted, safe)}
    case.status = "ANALYZED"
    audit(db, user, "analyze", case.id)
    db.commit()
    return view(case)
