"""Usage: python -m scripts.build_offline_index FOLDER (use a fresh INDEX_DIR to rebuild)"""
import sys
from pathlib import Path

from app.config import Settings
from app.services.intake import to_pdf, verify
from app.services.llm import GeminiLLM
from app.services.matcher import HybridCaseIndex

settings = Settings()
llm = GeminiLLM(settings)
index = HybridCaseIndex(settings.index_dir, llm.embed)
for path in sorted(Path(sys.argv[1]).iterdir()):
    if path.suffix.lower() not in (".pdf", ".jpg", ".jpeg", ".png"):
        continue
    pdf, text = to_pdf(path.read_bytes())
    case = verify(llm.extract(pdf), text)
    if not case.historical_resolution:
        print(f"skipped {path.name}: no resolution")
        continue
    case.doc_metadata.doc_type = "historical_solved_case"
    print(f"{path.name}: {index.add([case.model_dump()])} indexed")
