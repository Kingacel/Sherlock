# Sherlock: AI Investigative Assistant

| Folder | Contents |
|---|---|
| `frontend/` | Website |
| `backend/` | API, login, roles, scripts |
| `database/` | Models and additive schema repair |
| `ai_integration/` | Online (Gemini), offline rules, file intake, retrieval |

    pip install -r requirements-dev.txt
    export JWT_SECRET=a-random-string-of-32-or-more-characters
    export GEMINI_API_KEY=your-key        # not needed with AI_MODE=offline
    python -m backend.create_user BADGE --admin
    uvicorn backend.main:create_app --factory
    python -m pytest
