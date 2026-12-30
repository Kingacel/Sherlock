# Sherlock: AI Investigative Assistant

| Folder | Owner | Work |
|---|---|---|
| `data_processing/` | Member 1 | File intake, quote checks, phone scrubbing, data |
| `retrieval/` | Member 2 | Hybrid BM25 + FAISS search |
| `matching_model/` | Member 3 | Model calls, prompts, case comparison |
| `app/` | Member 4 | API, login, database, scripts |

Shared: `schemas.py` (the contract between folders).

    pip install -r requirements-dev.txt
    python -m pytest
    python -m app.create_user BADGE --admin
    python -m app.build_index FOLDER
    uvicorn app.main:create_app --factory

Set the variables in `.env.example` in your shell first.

## Team rules

- Branch from `main` as `member1/short-task-name` and change only your own folder.
- `app/` connects the other folders. The other three import only `schemas.py`.
- Changes to `schemas.py` or `.github/` need everyone's approval.
- Open a pull request; CI must pass and one teammate reviews.
- Never commit real case data or secrets.
