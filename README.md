# AI Moot Court

A voice-first, Indian-law advocacy training platform where law students argue constitutional and commercial disputes orally before a neutral AI Bench against an AI Opposing Counsel, followed by an independent 100-point courtroom scorecard.

---

## Key Features
- **3-Character Triangular Courtroom Stage:** Always-visible Hon'ble Bench (Judge), Opposing Counsel, and Your Counsel (anchored right) with ambient courtroom architecture backdrop, active-speaker spotlighting, live audio-reactive waveform rings, and smooth Framer Motion transitions.
- **Push-to-Talk Voice Loop (+ Text Fallback):** Click **Take the Floor** to speak (16kHz PCM streaming), click **Yield Floor** to submit. Includes a clean **Voice | Text** safety-net toggle for instant backup.
- **Deterministic Hearing State Machine:** Strict progression (`Opening` → `Main` → `Bench Q&A` → `Rebuttal` → `Closing` → `Completed`) with judicial interruption caps and SQLite session persistence.
- **Anti-Hallucination Citation Verifier:** Deterministically extracts and checks Indian constitutional Articles, statutory Sections, and Supreme Court precedents against verified Tier-1 case packs and a Tier-2 corpus before the Judge responds.
- **Resilient Multi-Provider Routing:**
  - **LLM Fallback Chain:** Primary Gemini (`gemini-4-hydrogen` / `gemini-3.8-flash`) → `gemini-3.5-flash-lite` → **Groq** (`openai/gpt-oss-120b`, auto-skipped if prompt > 7,000 est. tokens) → **OpenRouter** (`nvidia/nemotron-3.5-super-vl:free` for large dossiers & evaluations).
  - **STT Fallback Chain:** `gemini-transcribe-live-1` (`v1beta`) → Deepgram STT (`nova-2`, WAV / `linear16` 16kHz PCM) → Gemini multimodal audio (`gemini-3.8-flash` WAV upload).
  - **TTS Fallback Chain:** ElevenLabs (respects `DISABLE_ELEVENLABS=true`) → Deepgram Aura TTS → Gemini TTS (`gemini-3.8-flash-lite-tts`, `v1beta`) → zero-fail browser `window.speechSynthesis`.
- **Pre-Cached Judge Fillers:** 5 instant 0ms Judge reaction clips in `backend/static/audio_cache/`.
- **Independent Post-Hearing Evaluator:** Separates **Report A (Formal Case Judgment)** from **Report B (100-Point Advocacy Scorecard)** with deterministic math enforcement and clickable `Turn X` transcript references.
- **Practice Dashboard & Prep Workspace:** Select a matter, choose Petitioner/Respondent, review Proposition/Exhibits/Verified Authorities, draft a private 3-box brief, resume recent hearings, or jump directly to saved scorecards.

---

## Quick Start (2 Terminals)

### 1. Configure Environment
Copy `.env.example` to `.env` in the repository root and add your keys:
```powershell
Copy-Item .env.example .env
```

### 2. Terminal 1 — Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# Optional: regenerate 5 cached Judge filler MP3s if missing
.\.venv\Scripts\python.exe -m app.voice.precache_fillers
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Terminal 2 — Frontend (Vite + React)
```powershell
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173/** in Chrome or Edge.

---

## Environment Variables (`.env`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(required)* | Primary Google AI Studio key (backend only) |
| `GROQ_API_KEY` | `""` | Secondary fast LLM fallback (`openai/gpt-oss-120b`; skipped if > 7,000 est. tokens) |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | Groq OpenAI-compatible base URL |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Default Groq model |
| `OPENROUTER_API_KEY` | `""` | Tertiary large-context LLM fallback (dossiers & Phase 5 evaluations) |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter OpenAI-compatible base URL |
| `OPENROUTER_MODEL` | `nvidia/nemotron-3.5-super-vl:free` | Default OpenRouter model |
| `DEEPGRAM_API_KEY` | `""` | Backup TTS (`aura-orion-en` / `aura-asteria-en`) & fallback STT (`nova-2`) |
| `ELEVENLABS_API_KEY` | `""` | Optional primary TTS provider |
| `DISABLE_ELEVENLABS` | `true` | Dev toggle to preserve ElevenLabs free-tier credits |
| `USE_LOCAL_DB` | `true` | Local SQLite persistence (`backend/data/moot_court.db`) |
| `LLM_TIMEOUT_SECONDS` | `8.0` | Timeout before triggering LLM fallback on live turns |
| `GROQ_MAX_ESTIMATED_TOKENS` | `7000` | Token guard to avoid Groq free-tier 8K TPM limits |

---

## Verification Tests
```powershell
# Backend test suite (mocked, zero API spend)
cd backend
.\.venv\Scripts\pytest.exe -k "not live" -v

# Frontend type-check & production build
cd frontend
npx tsc --noEmit
npm run build
```

---

## Project Structure
```text
├── backend/
│   ├── app/
│   │   ├── agents/          # judge_agent, advocate_agent, evaluator_agent
│   │   ├── api/             # hearings.py (REST + WS + audio-ws), evaluations.py
│   │   ├── core/            # llm_router.py (4-step Gemini -> Flash-Lite -> Groq -> OpenRouter)
│   │   ├── courtroom/       # state_machine.py, session_store.py, evaluation_store.py
│   │   ├── legal_research/  # case_loader.py, citation_verifier.py, vector_store.py
│   │   ├── schemas/         # evaluation.py (100-pt rubric & judgment Pydantic models)
│   │   └── voice/           # stt_service.py, tts_router.py, precache_fillers.py
│   ├── data/                # 2 seeded Indian law cases, legal_corpus.json, optional PDFs in docs/
│   ├── static/audio_cache/  # 5 pre-cached instant Judge filler clips
│   └── tests/               # test_phase1..6.py
└── frontend/
    ├── public/avatars/      # judge.png, opponent.png, user_counsel.png
    ├── public/images/       # courtroom-ambient-bg.png
    └── src/
        ├── components/Courtroom/
        ├── hooks/           # useCourtroomAudio.ts, useHearingSession.ts
        ├── pages/           # Dashboard.tsx, Preparation.tsx, Results.tsx
        └── types/           # courtroom.ts
```
