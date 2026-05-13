# Sentinel MVP

Sentinel is a local-first behavioral trajectory awareness system.

It observes browsing behavior, computes explainable features, infers deterministic behavioral state, tracks trajectory momentum, and triggers calm interventions that preserve user agency.

## Implemented in this repo

- Chrome Extension (MV3) observability layer
- FastAPI local backend (`127.0.0.1:8765`)
- SQLite persistence
- Event ingestion pipeline with immutable replayable records
- Feature extraction engine
- Deterministic behavioral classifier
- Trajectory engine
- Intervention engine
- Replay timeline + annotation UI
- Personalized trigger profile learning
- OpenRouter reflective endpoint (non-core logic)
- Automated backend tests + GitHub CI

## Architecture at a glance

`Extension Events -> /events/ingest -> raw_events + derived_features -> behavioral_states -> trajectory_updates -> interventions`

Also emits canonical derived raw events:

- `behavioral_state_change`
- `trajectory_update`
- `intervention_triggered`
- `idle_break` (new session boundary)
- `intervention_accepted`

## Quick start (Windows PowerShell)

### 1) Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8765
```

### 2) Extension

1. Open `chrome://extensions`
2. Turn on Developer mode
3. Click Load unpacked
4. Select `/extension`

### 3) Dashboard and docs

- Dashboard: [http://127.0.0.1:8765/dashboard](http://127.0.0.1:8765/dashboard)
- API docs: [http://127.0.0.1:8765/docs](http://127.0.0.1:8765/docs)

## Configuration

Copy `backend/.env.example` to `backend/.env`.

- `DATABASE_PATH=./sentinel.db`
- `DEVICE_ID=desktop_01`
- `OPENROUTER_API_KEY=...`
- `OPENROUTER_MODEL=openai/gpt-4o-mini`

## Endpoints (MVP)

- `POST /events/ingest`
- `GET /timeline?limit=200`
- `POST /replay/annotate`
- `GET /states/latest`
- `GET /interventions/latest`
- `GET /interventions/pending`
- `POST /interventions/{id}/accept`
- `GET /trigger-profiles?limit=50`
- `POST /annotations`
- `POST /confessions`
- `POST /reflect`

## How to test locally (step-by-step)

### A) Run backend tests

```powershell
cd backend
python -m pytest -q
```

Expected: `7 passed`.

### B) Simulate deterministic escalation flow

Keep backend running, then in a second terminal:

```powershell
cd backend
python scripts/simulate_events.py
```

Expected behavior:

- risk values trend upward across simulated events
- state transitions toward `novelty_seeking` / `dopamine_seeking` / `compulsive`
- `/interventions/latest` eventually returns `available: true`

### C) Manual API smoke tests

1. Post a single event:

```powershell
curl -X POST "http://127.0.0.1:8765/events/ingest" `
  -H "Content-Type: application/json" `
  -d "{\"event_id\":\"evt_manual_1\",\"schema_version\":\"0.1.0\",\"timestamp\":1747092201,\"device_id\":\"desktop_01\",\"event_type\":\"tab_focus\",\"app\":\"chrome\",\"url\":\"https://www.youtube.com/watch?v=abc\",\"tab_title\":\"Test Video\",\"duration_ms\":120000,\"payload\":{\"recommendation_depth\":8}}"
```

2. Check state:

```powershell
curl "http://127.0.0.1:8765/states/latest"
```

3. Check timeline:

```powershell
curl "http://127.0.0.1:8765/timeline?limit=10"
```

### D) Replay annotation and trigger learning

1. Take an `event_id` from timeline.
2. Annotate turning point:

```powershell
curl -X POST "http://127.0.0.1:8765/replay/annotate" `
  -H "Content-Type: application/json" `
  -d "{\"event_id\":\"evt_manual_1\",\"annotation\":\"This was the turning point.\",\"category\":\"self_identified_trigger\"}"
```

3. Inspect trigger profile learning:

```powershell
curl "http://127.0.0.1:8765/trigger-profiles"
```

Expected: score entry like `host::www.youtube.com` with `sample_size >= 1`.

### E) Extension behavior checks

1. Open/close/switch tabs quickly and browse for ~1-2 minutes.
2. Confirm timeline populates with:
   - `tab_focus`, `tab_blur`, `navigation`, `rapid_switching`, `scrolling_burst`, `youtube_watch`
3. When risk escalates:
   - extension badge count increases
   - gentle toast appears in active tab
   - popup shows latest intervention
4. Click `Accept Intervention` in popup:
   - backend records acceptance
   - raw event `intervention_accepted` appears in timeline

## Test cases included

Backend unit tests:

- `backend/tests/test_classifier.py`
- `backend/tests/test_features.py`
- `backend/tests/test_trajectory.py`
- `backend/tests/test_trigger_learning.py`

These validate:

- low/high risk state inference
- rapid switching feature extraction
- trajectory escalation detection
- personalized trigger learning from annotations/confession text

## GitHub hygiene

- CI workflow runs on push/PR: `.github/workflows/ci.yml`
- Dependency versions pinned in `backend/requirements.txt`
- Local secrets ignored via `.gitignore` (`backend/.env`, `*.db`)

## Current scope and boundaries

- Local-first by default
- Deterministic explainable core logic
- LLM is advisory/reflection only
- No punitive controls, no blocking, no coercive monitoring
