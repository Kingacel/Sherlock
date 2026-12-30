from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile

from ..auth import audit, current_user, get_db
from ..services.intake import to_pdf, verify
from .cases import read_upload

router = APIRouter(prefix="/api/v1/admin")


@router.post("/historical/ingest", status_code=201)
def ingest(files: list[UploadFile], request: Request, db=Depends(get_db), user=Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Admin only")
    state = request.app.state
    cases = []
    for file in files:
        try:
            pdf, text = to_pdf(read_upload(file, state.settings.max_upload_bytes))
        except ValueError as exc:
            raise HTTPException(415, f"{file.filename}: {exc}") from exc
        case = verify(state.llm.extract(pdf), text)
        if not case.historical_resolution:
            raise HTTPException(422, f"{file.filename}: no recorded resolution")
        case.doc_metadata.doc_type = "historical_solved_case"
        cases.append(case.model_dump())
        audit(db, user, "ingest", file.filename or "")
    total = state.index.add(cases)
    db.commit()
    return {"ingested": len(cases), "total": total}
