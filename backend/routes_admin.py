import logging

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile

from ai_integration.data_processing.intake import to_pdf, verify
from schemas import Resolution

from .routes_cases import read_upload
from .security import audit, current_user, get_db

router = APIRouter(prefix="/api/v1/admin")
log = logging.getLogger(__name__)


@router.post("/historical/ingest", status_code=201)
def ingest(files: list[UploadFile], request: Request, db=Depends(get_db), user=Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Admin only")
    state = request.app.state
    ingested, skipped = 0, []
    for file in files:  # one bad file must not lose the rest of the batch
        try:
            pdf, text = to_pdf(read_upload(file, state.settings.max_upload_bytes))
            case = verify(state.llm.extract(pdf), text)
            if not case.historical_resolution or case.historical_resolution == Resolution():
                raise ValueError("no recorded resolution")
            case.doc_metadata.doc_type = "historical_solved_case"
            state.index.add([case.model_dump()])
        except HTTPException as exc:
            skipped.append({"file": file.filename, "reason": exc.detail})
        except Exception as exc:
            log.exception("Could not ingest a file")
            skipped.append({"file": file.filename, "reason": str(exc)})
        else:
            ingested += 1
            audit(db, user, "ingest", file.filename or "")
    db.commit()
    result = {"ingested": ingested, "total": len(state.index.cases)}
    return {**result, "skipped": skipped} if skipped else result
