# Sentinel MVP

Local-first behavioral trajectory awareness system.

## What this includes

- Chrome extension skeleton (MV3)
- FastAPI backend
- SQLite event + state storage
- Deterministic behavioral classifier
- Trajectory engine
- Intervention engine
- Timeline replay APIs
- Lightweight local dashboard
- OpenRouter integration (for reflective chat only)

## Quick start

### 1) Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8765
```

### 2) Extension

1. Open `chrome://extensions`
2. Enable Developer mode
3. Load unpacked: `extension/`

### 3) Dashboard

Open:

- http://127.0.0.1:8765/dashboard
- http://127.0.0.1:8765/docs

## Local configuration

Copy `backend/.env.example` to `backend/.env` and set values.

Key settings:

- `DATABASE_PATH`
- `DEVICE_ID`
- `OPENROUTER_API_KEY`
- `OPENROUTER_MODEL`

## Notes

- System is local-first and explainable.
- Classifier and trajectory are deterministic rules in this MVP.
- LLM is used only for reflective conversation/explanations.
