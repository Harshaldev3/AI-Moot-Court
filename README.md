# AI Moot Court — Virtual Indian Law Bench

An interactive, voice-first **AI Moot Court simulation platform** where law students practice live oral arguments against a reactive **AI Opposing Counsel** and a **Hon'ble AI Judge**, backed by deterministic citation verification and an independent **100-point rubric evaluator**.

| Resource | Link |
| :--- | :--- |
| **Live Demo (Deployed App)** | `<!-- PASTE_VERCEL_OR_DEPLOYED_URL_HERE -->` |
| **Full Video Walkthrough (YouTube)** | `https://youtu.be/m63vpU41Lp0` |
| **Stack** | FastAPI · React (Vite) · Deepgram (`en-IN`) · ElevenLabs · Gemini / Groq / OpenRouter |

---

## Key Features

* **Real-Time Voice & Text Courtroom:** Push-to-talk Indian-English STT (`Deepgram nova-3`, `en-IN`) with automatic WAV packaging, low-latency TTS (`ElevenLabs` / `Deepgram Aura-2` with browser `en-IN` fallback), and audio-synced spotlighting.
* **Anti-Hallucination Citation Verifier:** Deterministically checks spoken and written statute/case citations against verified Indian legal authorities. Fabricated sections (e.g., `"Section 68B"` or `"Section 999"`) trigger an immediate red flag on stage and a live Bench reprimand.
* **Reactive (Non-Scripted) Bench & Opposing Counsel:**
  * Opposing Counsel must directly confront the user's latest statement before advancing her legal argument.
  * The Judge dynamically injects a **`BENCH REPRIMAND`** if counsel cites an unverified law or makes off-topic/frivolous submissions.
* **Audio-Synced Progressive Transcript:** Future AI turns stay hidden from the Courtroom Transcript until playback begins, preventing early leaks.
* **Clickable Plain-English Citation Popovers:** Every verified badge (`STAT-IT-69A`, `CASE-SHREYA-SINGHAL`, etc.) opens the exact statutory provision and a plain-English takeaway for quick verification.
* **Independent 100-Point Evaluator:** Generates a formal judgment and evidence-linked scorecard (`Petitioner` vs. `Respondent`) with clickable `Turn` badges referencing the exact transcript line.
* **Deliberation Overlay & Synthesized Courtroom SFX:** Dark-glass deliberation state while auditing, plus lightweight Web Audio API gavel knocks and floor cues (zero external MP3 dependencies).
* **Resilient Multi-Provider LLM Router:** Automatic fallback chain (`Gemini` → `Groq` → `OpenRouter`) with per-call timeouts and a session circuit breaker.

---

## System Architecture

```mermaid
flowchart LR
    U[User Mic / Browser UI<br/>React + Vite] -->|16kHz WAV / Text| API[FastAPI Backend]
    
    subgraph Pipeline [Live Hearing Pipeline]
        API --> STT[STT Router<br/>Deepgram nova-3 en-IN<br/>Fallback: Gemini Flash]
        STT --> VER[Deterministic Citation Verifier<br/>Verified Indian Statutes DB]
        VER --> SM[Courtroom State Machine<br/>Opening · Main · Bench Q&A · Reprimand]
        SM --> LLM[Multi-Provider LLM Router<br/>Gemini → Groq → OpenRouter]
        LLM --> TTS[TTS Router<br/>ElevenLabs / Deepgram Aura-2<br/>Speed 0.85–0.88x]
    end

    TTS -->|Ordered audio_turns + Flags| U
    SM -->|Adjourn & Evaluate| EVAL[Independent Evaluator Agent<br/>100-Pt Rubric + Formal Judgment]
    EVAL --> DB[(SQLite / Local DB)]
```

---

## Courtroom State Machine & Evaluation Flow

```mermaid
stateDiagram-v2
    [*] --> Dashboard
    Dashboard --> Preparation : Select Case & Side
    Preparation --> Opening_Human : Enter Courtroom
    Opening_Human --> Opening_AI : Yield Floor
    Opening_AI --> Main_Human
    Main_Human --> Main_AI : Yield Floor
    Main_AI --> Judicial_QA
    Judicial_QA --> Main_Human : Continue Argument

    Opening_Human --> Bench_Reprimand : Unverified Citation / Off-Topic
    Main_Human --> Bench_Reprimand : Unverified Citation / Off-Topic
    Bench_Reprimand --> Main_Human : Return to Legal Issue

    Main_Human --> Deliberation : Adjourn & Evaluate
    Judicial_QA --> Deliberation : Adjourn & Evaluate
    Deliberation --> Scorecard : Formal Judgment & 100-Pt Audit
    Scorecard --> [*]
```

---

## Seeded Indian Law Cases

### 1. Constitutional Law — *Aarav Mehta & Anr. v. Union of India & Ors.*
* **Court:** Supreme Court of India (Article 32 Writ Petition)
* **Issue:** Challenge to an emergency **Section 69A (IT Act, 2000)** online takedown order on free speech grounds under **Article 19(1)(a)** and **Article 19(2)** (procedural safeguards, *proximate nexus*, and proportionality).
* **Key Authorities:** Article 19(1)(a) & 19(2), Section 69A IT Act, *Shreya Singhal v. Union of India*, *Anuradha Bhasin v. Union of India*, *K.S. Puttaswamy v. Union of India*, *S. Rangarajan v. P. Jagjivan Ram*.

### 2. Contract Law — *Narmada Precision Components Pvt. Ltd. v. Kaveri Solar Grid Ltd.*
* **Court:** High Court of Judicature at Bombay (Commercial Division)
* **Issue:** 11-week solar component delivery delay caused by a maritime canal disruption—testing **Force Majeure**, frustration under **Section 56**, and cover damages under **Section 73** of the Indian Contract Act, 1872.
* **Key Authorities:** Section 56 & Section 73 (Indian Contract Act, 1872), *Satyabrata Ghose v. Mugneeram Bangur & Co.*

---

## Project Structure

```text
├── backend/
│   ├── api/                 # FastAPI routes (hearings, evaluations, cases)
│   ├── agents/              # advocate_agent, judge_agent, evaluator_agent
│   ├── core/                # config.py, multi-provider llm_router.py
│   ├── courtroom/           # state_machine.py, citation_verifier.py
│   ├── data/                # Seeded case JSONs & local SQLite DB (gitignored)
│   ├── voice/               # stt_service.py (Deepgram en-IN), tts_router.py
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/      # CourtroomStage, Citation Popovers, Transcript
    │   ├── hooks/           # useCourtroomAudio, useHearingSession
    │   ├── pages/           # Dashboard, Preparation, Hearing, Results
    │   └── utils/           # courtroomSfx.ts (Web Audio API gavel & cues)
    ├── vercel.json          # SPA rewrite rule for React Router
    └── package.json
```

---

## Local Setup & Installation

### Prerequisites
* **Python 3.11+**
* **Node.js 18+** & **npm**
* API Keys: `GEMINI_API_KEY` (required), plus optional `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `DEEPGRAM_API_KEY`, and `ELEVENLABS_API_KEY`.

### 1. Clone the Repository
```bash
git clone <your-repo-url>
cd <your-repo-folder>
```

### 2. Configure Backend & Environment Variables
Create a `.env` file in the backend/root directory (never commit `.env` to GitHub):

```env
# Primary LLM, STT fallback, TTS & Embeddings (Google AI Studio)
GEMINI_API_KEY=<your_gemini_api_key>

# Secondary LLM Fallback — Groq (OpenAI-compatible endpoint)
GROQ_API_KEY=<your_groq_api_key>
GROQ_BASE_URL=[https://api.groq.com/openai/v1](https://api.groq.com/openai/v1)
GROQ_MODEL=openai/gpt-oss-120b

# Tertiary LLM Fallback — OpenRouter
OPENROUTER_API_KEY=<your_openrouter_api_key>
OPENROUTER_BASE_URL=[https://openrouter.ai/api/v1](https://openrouter.ai/api/v1)
OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free

# Voice Providers (set DISABLE_ELEVENLABS=true to save credits while testing)
DEEPGRAM_API_KEY=<your_deepgram_api_key>
ELEVENLABS_API_KEY=<your_elevenlabs_api_key>
DISABLE_ELEVENLABS=true

# Database
USE_LOCAL_DB=true
LOCAL_DB_PATH=backend/data/moot_court.db

# CORS
BACKEND_CORS_ORIGINS=http://localhost:5173,[http://127.0.0.1:5173](http://127.0.0.1:5173)
```

Install dependencies and start the FastAPI server:
```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
*(If your entry file is `backend/main.py`, run `uvicorn main:app --reload --port 8000`.)*

### 3. Start the Frontend
```bash
cd frontend
npm install
```
Create `frontend/.env` with:
```env
VITE_API_BASE_URL=http://localhost:8000
VITE_WS_BASE_URL=ws://localhost:8000
```
Run the dev server:
```bash
npm run dev
```
Open `http://localhost:5173` in your browser and allow microphone access.

---

## How to Use (Judge & Evaluator Quick Test)

1. **Select a Case & Side:** From the **Practice Dashboard**, pick Constitutional or Contract Law and choose Petitioner or Respondent.
2. **Review Brief (or Skip):** Inspect **Exhibits & Proofs** and **Verified Authorities** on the Preparation screen, or click **Skip Prep & Enter Courtroom**.
3. **Deliver a Real Argument (Voice or Text):** Click **Take the Floor**, present your argument, and click **Yield Floor**. Listen to Opposing Counsel's rebuttal and click any verified citation chip (e.g., `STAT-IT-69A`) to view the underlying law in plain English.
4. **Test Anti-Hallucination Live:** Invent any fake section number (e.g., *"Section 999 of the Cyber Act"*) or ask an off-topic question. Watch the red **Unverified Citation Flagged** warning trigger and the AI Judge issue a live **`BENCH REPRIMAND`**.
5. **Adjourn & Audit:** Click **Adjourn & Evaluate** in the top bar to open the Deliberation screen, then review the **100-Point Scorecard**, Formal Judgment, and clickable `Turn` reference drawer.

---

## Deployment

* **Frontend (Vercel):** Set Root Directory to `frontend`, Framework to `Vite`, include `frontend/vercel.json` for SPA routing, and configure `VITE_API_BASE_URL` (`https://...`) and `VITE_WS_BASE_URL` (`wss://...`).
* **Backend (Docker / Hugging Face Spaces / Render):** Deploy `backend/` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, add all `.env` secrets in the platform dashboard, and set `BACKEND_CORS_ORIGINS` to your deployed Vercel URL.

---

## License

Built for hackathon demonstration and educational practice. Legal simulations are for training purposes and do not constitute formal legal advice.
