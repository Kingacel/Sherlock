import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import Response

from ai_integration.data_processing.intake import to_pdf, verify
from ai_integration.matching_model.llm import LLMError
from schemas import Analyze, Extraction, Reply

from database import Investigation
from .report import to_docx
from .security import audit, current_user, get_db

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


def questions_of(case: Investigation) -> list[dict]:
    """Stored rows may be null or incomplete."""
    return [{"qa_id": q["qa_id"], "question_text": q.get("question_text") or "", "answer_text": q.get("answer_text")}
            for q in case.qa or [] if isinstance(q, dict) and "qa_id" in q]


def view(case: Investigation) -> dict:
    return {
        "investigation_id": case.id,
        "status": case.status,
        "extracted_json": Extraction.model_validate(case.extracted or {}).model_dump(),
        "questions": questions_of(case),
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
    try:
        extracted = verify(state.llm.extract(pdf), text)
    except LLMError as exc:
        raise HTTPException(502, f"Could not read the document, try again: {exc}") from exc
    if extracted == Extraction():
        raise HTTPException(422, "No case facts found in this document")
    missing = extracted.gap_check.missing_critical_fields
    try:
        questions = state.llm.questions(missing) if missing else []
    except LLMError:
        questions = []
    if missing and not questions:
        questions = [f"Please add details on: {m.replace('_', ' ')}" for m in missing[:5]]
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


@router.get("/{case_id}/report.docx")
def report_docx(found=Depends(owned)):
    case, db, user = found
    audit(db, user, "download", case.id)
    db.commit()
    data = {"facts": case.extracted, "analysis": case.report}
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(to_docx(data), media_type=kind)


@router.patch("/{case_id}/facts")
def confirm_facts(body: Extraction, request: Request, found=Depends(owned)):
    case, db, user = found
    if body == Extraction():
        raise HTTPException(422, "No case facts supplied")
    case.extracted = verify(body, case.raw_text or "").model_dump()
    pending = any(q["answer_text"] is None for q in questions_of(case))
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
    if set(answers) - {q["qa_id"] for q in questions_of(case)}:
        raise HTTPException(422, "Unknown qa_id")
    case.qa = [{**q, "answer_text": answers.get(q["qa_id"], q["answer_text"])} for q in questions_of(case)]
    if all(q["answer_text"] for q in questions_of(case)):
        try:
            merged = request.app.state.llm.merge(case.extracted, case.qa)
        except LLMError as exc:
            raise HTTPException(502, f"Could not apply the answers, send them again: {exc}") from exc
        case.extracted = verify(merged, case.raw_text or "").model_dump()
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
    facts = Extraction.model_validate(case.extracted or {})
    fields = facts.retrieval_fields
    matches = state.index.search(fields.bm25_keywords, fields.sanitized_matching_text, body.top_k)
    # Send only what is needed: no document metadata or verbatim quotes from past cases.
    safe = [
        {**m, "case": {k: m["case"][k] for k in ("classification", "retrieval_fields", "historical_resolution")}}
        for m in matches
    ]
    try:
        markdown = state.llm.analyze(facts.model_dump(), safe)
        case.status = "ANALYZED"
    except LLMError:
        markdown = "The written analysis is unavailable right now. Matched cases are listed; run analysis again."
    case.report = {"matches": safe, "markdown": markdown}
    audit(db, user, "analyze", case.id)
    db.commit()
    return view(case)
