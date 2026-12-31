"""Usage: python -m app.build_index FOLDER (use a fresh INDEX_DIR to rebuild)"""
import sys
from pathlib import Path

from backend.config import Settings
from ai_integration.data_processing.intake import to_pdf, verify
from ai_integration.service import AIService
from ai_integration.retrieval.matcher import HybridCaseIndex
from schemas import Resolution

settings = Settings()
llm = AIService(settings)
index = HybridCaseIndex(settings.index_dir + ("_offline" if llm.uses_local_vectors else ""), llm.embed)
for path in sorted(Path(sys.argv[1]).iterdir()):
    if path.suffix.lower() not in (".pdf", ".jpg", ".jpeg", ".png"):
        continue
    try:
        pdf, text = to_pdf(path.read_bytes())
        case = verify(llm.extract(pdf), text)
        if not case.historical_resolution or case.historical_resolution == Resolution():
            print(f"skipped {path.name}: no resolution")
            continue
        case.doc_metadata.doc_type = "historical_solved_case"
        print(f"{path.name}: {index.add([case.model_dump()])} indexed")
    except Exception as exc:
        print(f"skipped {path.name}: {exc}")
