# Similar Case Detection

| Folder | Owner | Work |
|---|---|---|
| `data_processing/` | Member 1 | Cleaning and splits |
| `retrieval/` | Member 2 | Candidate search |
| `matching_model/` | Member 3 | Baseline, model, evaluation |
| `app/` | Member 4 | API and UI |

Shared: `shared/`, `config/`, `data/`, `docs/`, `tests/`, `scripts/`.

Test: `pip install pytest && python -m pytest`

Each folder is a Python package, for example `from retrieval.search import find`.
See `docs/CONTRIBUTING.md`.
