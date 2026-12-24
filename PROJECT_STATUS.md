# AI Moot Court — Project Status

Last updated: **Phase 6 Complete — MVP Ready for Demo**

## Architecture Summary
Voice-first, Indian-law advocacy training platform built for a hackathon MVP.
- **Frontend:** React + TypeScript + Vite + Tailwind CSS + Framer Motion (Practice Dashboard, Argument Prep Screen, 3-character triangular courtroom stage with ambient architecture backdrop, Web Audio API PCM capture + `AnalyserNode` waveform rings, browser speech fallback, and two-report Judgment & Scorecard UI)
- **Backend:** Python 3.13 + FastAPI + WebSockets + Pydantic v2
- **Database / Vector Store:** Supabase PostgreSQL + `pgvector` (with `USE_LOCAL_DB=true` SQLite persistence fallback for `hearing_sessions` and `evaluations`)
- **Resilient Multi-Provider Routing:**
  - **LLM Router (`app/core/llm_router.py`):** 4-step chain: Primary Gemini (`gemini-4-hydrogen` Judge/Evaluator, `gemini-3.8-flash` Advocate) → `gemini-3.5-flash-lite` → **Groq** (`openai/gpt-oss-120b`, auto-skipped if prompt > 7,000 est. tokens) → **OpenRouter** (`nvidia/nemotron-3.5-super-vl:free` for large dossiers & evaluations). Backward compatible with `SECONDARY_LLM_API_KEY`.
  - **STT Service (`app/voice/stt_service.py`):** `gemini-transcribe-live-1` (`v1beta` Live API) → Deepgram STT (`nova-2`, valid RIFF/WAV + `linear16` 16kHz PCM retry) → Gemini multimodal audio (`gemini-3.8-flash` WAV upload). Clean end-user error messaging (never exposes raw tracebacks or provider names).
  - **TTS Router (`app/voice/tts_router.py`):** ElevenLabs (respects `DISABLE_ELEVENLABS=true`) → Deepgram Aura TTS (`aura-orion-en` Judge / `aura-asteria-en` Advocate) → Gemini TTS (`gemini-3.8-flash-lite-tts`, explicit `v1beta`, `speech_metadata` direction) → zero-fail browser fallback (`fallback_to_browser: true`).
  - **Pre-cached Judge Fillers:** 5 instant 0ms clips in `backend/static/audio_cache/` served at `/static/audio_cache/*`.

---

## Phase Roadmap
- [x] **Phase 1:** Repo setup, curated Indian law cases, `google-genai` client wrapper, deterministic citation verifier, Tier-2 vector retrieval
- [x] **Phase 2:** Resilient provider routers, deterministic hearing state machine, SQLite session persistence, isolated Judge & Advocate agents, REST + WebSocket hearing endpoints
- [x] **Phase 3:** Voice pipeline (push-to-talk streaming STT + low-latency sentence-chunked TTS + 5 pre-cached Judge filler clips + `/hearings/{session_id}/audio-ws`)
- [x] **Phase 4:** Animated 2.5D courtroom stage UI (frontend)
- [x] **Phase 4.5:** 3-character triangular courtroom stage overhaul, ambient background layer & end-user copy polish
- [x] **Phase 5:** Independent post-hearing evaluator & scorecard UI
- [x] **Phase 6:** STT & error-banner fixes, dual Groq+OpenRouter router, always-visible Adjourn & Evaluate, Practice Dashboard, Argument Prep Screen, README & demo hardening

---

## Completed Files (Phase 6)
### Backend
- `.env.example` & `backend/app/config.py` (added `GROQ_*`, `OPENROUTER_*`, `GROQ_MAX_ESTIMATED_TOKENS=7000`, `STT_FALLBACK_MODEL=gemini-3.8-flash`, `docs_dir`)
- `backend/app/core/llm_router.py` (upgraded to 4-step chain Gemini → Flash-Lite → Groq [with 7k token TPM guard] → OpenRouter, plus legacy `SECONDARY_LLM_API_KEY` compatibility)
- `backend/app/voice/stt_service.py` (deterministic `pcm16_to_wav`, `v1beta` Live API client, Deepgram WAV + `linear16` fallback retry, `gemini-3.8-flash` multimodal audio fallback replacing `gemini-transcribe-1` 404, clean `USER_FRIENDLY_STT_ERROR`)
- `backend/app/api/hearings.py` (added `GET /hearings` recent sessions endpoint with evaluation scores; replaced raw STT exception output with `USER_FRIENDLY_STT_ERROR`)
- `backend/app/api/evaluations.py` (enabled early adjournment evaluation once `>= 1` turn is recorded)
- `backend/app/main.py` (mounted `/static/docs`, added `GET /api/cases/{case_id}/docs`, updated `/health` to report Groq & OpenRouter flags)
- `backend/tests/test_phase6.py`
- Updated: `backend/tests/test_phase2.py` (aligned fallback test with exact 4-step order)

### Frontend
- `frontend/src/types/courtroom.ts` (added `PrepBrief`, `RecentHearingSummary`, `CaseDocLink`)
- `frontend/src/hooks/useHearingSession.ts` (added `prepBrief` forwarding and `resumeHearing`)
- `frontend/src/components/Courtroom/TopCourtroomBar.tsx` (always-visible gold-bordered outline **Adjourn & Evaluate** button; disabled at 0 turns with tooltip, enabled at `>= 1` turn)
- `frontend/src/pages/Dashboard.tsx` (2 rich case cards, direct Petitioner/Respondent side picker, Recent Hearings list with Resume Hearing / View Scorecard)
- `frontend/src/pages/Preparation.tsx` (tabbed Proposition / Exhibits / Verified Authorities reader + optional PDF downloads + 3-box private Argument Brief + Enter Courtroom + Skip Prep link)
- `frontend/src/App.tsx` (complete flow: `Dashboard` → `Preparation` → `Courtroom` → `Results`)

### Docs
- `README.md` (setup, `.env` table, 2-terminal run commands, verification commands, project layout)

## Verified Tests & Builds
- **Backend Mocked Regression Suite (Phases 1–6):** **25/25 PASSED**
  - `test_phase1.py`: 9/9 PASSED
  - `test_phase2.py`: 5/5 PASSED
  - `test_phase3.py`: 5/5 PASSED *(adjusted minimum buffer guard from 640 → 64 bytes so short test buffers exercise the fallback chain)*
  - `test_phase5.py`: 2/2 mocked PASSED
  - `test_phase6.py`: 4/4 PASSED (`4_step_llm_router_gemini_groq_openrouter`, `groq_skipped_automatically_for_large_prompts`, `wav_packaging_and_clean_stt_error_message`, `list_hearings_and_single_turn_evaluation`)
- **Frontend TypeScript (`npx tsc --noEmit`):** **0 errors**
- **Frontend Production Build (`npm run build`):** **PASSED** (`dist/assets/index-FdcopNUk.js`, 3.84s)

## Known Issues
- Add `GROQ_API_KEY` and/or `OPENROUTER_API_KEY` to your local `.env` to activate the live Steps 3 & 4 cloud fallbacks alongside `GEMINI_API_KEY`.
- Background dev servers were stopped during an earlier platform restart; restart them with the 2-terminal commands in `README.md` (or ask me to start them for you).
