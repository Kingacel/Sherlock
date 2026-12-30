# AI Investigative Assistant: backend

```bash
cd backend
pip install -r requirements-dev.txt
export JWT_SECRET=$(openssl rand -hex 32) GEMINI_API_KEY=your-key
python -m scripts.create_user ADMIN01 --admin
uvicorn app.main:create_app --factory --reload   # docs at /docs
pytest                                           # no API key needed
```

Environment variables are read from the shell; `.env.example` lists the main ones.

Flow: scan -> answer questions (`phase1-reply`) and/or confirm facts (`PATCH facts`) -> analyze.

## Limits
- Tests use a fake LLM, so real Gemini calls are untested by CI.
- Scans and images have no text layer, so `quote_verified` is null: check those by hand.
- Name and address removal relies on the model; only Indian mobile numbers are also scrubbed in code.
- Historical cases live in `case_index_store/` (not a SQL table). Run one server process.
- Use synthetic or public data with the cloud API. No login rate limiting or encryption at rest yet.
