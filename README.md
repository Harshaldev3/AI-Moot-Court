<div align="center">

# ⚖️ AI Moot Court — Virtual Indian Law Bench

**Practice live oral advocacy against a reactive AI Opposing Counsel and an Hon'ble AI Judge — backed by deterministic Indian statute verification and an independent 100-point rubric evaluator.**

[![Watch Full Demo](https://img.shields.io/badge/▶_Watch_Full_Demo-YouTube-FF0000?style=for-the-badge&logo=youtube&logoColor=white)](https://youtu.be/m63vpU41Lp0)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](#system-architecture)
[![React + Vite](https://img.shields.io/badge/React_18_+_Vite-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](#system-architecture)
[![Deepgram en-IN](https://img.shields.io/badge/STT-Deepgram_en--IN-13EF93?style=for-the-badge)](#system-architecture)
[![Multi-LLM Router](https://img.shields.io/badge/LLM_Router-Gemini_→_Groq_→_OpenRouter-4285F4?style=for-the-badge)](#system-architecture)

<br/>

[![AI Moot Court Live Demo Walkthrough](https://img.youtube.com/vi/m63vpU41Lp0/hqdefault.jpg)](https://youtu.be/m63vpU41Lp0)

*Click the preview above to watch the full live courtroom simulation (real-time voice, live Bench reprimand, and 100-point audit).*

</div>

| Resource | Link |
| :--- | :--- |
| **Live Demo (Deployed App)** | `<!-- PASTE_VERCEL_OR_DEPLOYED_URL_HERE -->` |
| **Full Video Walkthrough (YouTube)** | [https://youtu.be/m63vpU41Lp0](https://youtu.be/m63vpU41Lp0) |
| **Jurisdiction & Law** | Indian Constitutional Law (Art. 19, Sec. 69A IT Act) & Commercial Contract Law (Sec. 56, 73 ICA) |

---

## Why This Exists

Most AI legal tools are passive chatbots that agree with anything the user types—even fabricated laws. **AI Moot Court** is built like an actual Indian courtroom:
* **It listens in Indian English (`en-IN`)** and responds out loud with courtroom pacing and subtle Web Audio gavel cues.
* **It never lets hallucinations slide:** citing a fake section or going off-topic triggers a deterministic verifier and an instant **`BENCH REPRIMAND`**.
* **It scores without bias:** once adjourned, an independent Evaluator Agent audits the complete transcript and links every single mark back to the exact turn spoken.

---

## 🏛️ Experience the App (Inside This README)

Below is an actual live sequence from the platform (*Aarav Mehta & Anr. v. Union of India & Ors.* — Supreme Court of India, Article 32 Writ Petition) showing how the app behaves in real time.

### Stage 1 — Case Dossier & Preparation
Before stepping into the courtroom, counsel picks a side (**Petitioner** or **Respondent**) and inspects the case brief, **Exhibits & Proofs** (`Exhibit R1`, `Exhibit R2`), and **Verified Authorities** (`STAT-IT-69A`, `CASE-SHREYA-SINGHAL`, `CASE-ANURADHA-BHASIN`, `CASE-PUTTASWAMY`).

---

### Stage 2 — Live Voice Argument & Clickable Verified Authorities
Counsel clicks **Take the Floor**, argues via microphone, and clicks **Yield Floor**. The bottom **Courtroom Transcript** stays strictly synced to audio playback—nothing leaks early.

> **🎙️ Turn 1 — Petitioner (Live Voice):**
> *"My Lord, the emergency takedown order under Section 69A violates my fundamental right to free speech under Article 19(1)(a). No prior hearing or reasoned order was provided."*
>
> **👩‍⚖️ Turn 2 — AI Opposing Counsel (Live Audio Rebuttal):**
> *"My Lord, while Petitioner invokes Article 19(1)(a), the restriction falls squarely under Article 19(2) public order. Under `STAT-IT-69A` and `CASE-SHREYA-SINGHAL`, emergency blocking is constitutionally valid where third-party weaponization threatens critical power-grid infrastructure, as evidenced by `Exhibit R1`."*

> [!TIP]
> **Interactive Citation Popover (`STAT-IT-69A` — Clicked On Stage)**
> * **Provision:** Section 69A, Information Technology Act, 2000
> * **Plain-English Takeaway:** Empowers the Central Government to block public access to online information on narrow grounds (sovereignty, security of the State, public order), subject to written reasons and procedural review safeguards upheld in *Shreya Singhal*.

---

### Stage 3 — Stress Test: Ragebait & Fabricated Citations (Proof It's Not Hardcoded)
To prove the courtroom is genuinely reactive, counsel deliberately goes off-topic or invents a non-existent statute:

> **🎙️ Turn 3 — Petitioner (Live Stress Test):**
> *"My Lord, can I use Section 69A to book a beach party for free of cost?"*

> [!CAUTION]
> **🔨 LIVE BENCH REPRIMAND — Hon'ble Judge (Gavel Knock Triggered)**
> *"Counsel, this is the Supreme Court of India, not a travel concierge. Section 69A of the IT Act governs emergency online blocking for public order—it has zero relevance to booking a beach party. Confine your submissions strictly to the constitutional validity of the 11 March 2026 order."*
>
> *(When a fake statute like `"Section 68B"` or `"Section 999"` is spoken, the deterministic verifier also flashes **`🔴 Unverified Citation Flagged`** on stage before the Judge responds.)*

---

### Stage 4 — Adjourn & Deliberation Overlay
Clicking **`Adjourn & Evaluate`** in the top bar triggers a double gavel knock and transitions to a dark-glass **Deliberation Overlay**:
1. *Reviewing complete hearing transcript...*
2. *Auditing cited statutes and precedents...*
3. *Evaluating advocacy across the 100-point rubric...*
4. *Drafting Formal Judgment & Scorecard...*

---

### Stage 5 — Formal Judgment & 100-Point Evidence-Linked Scorecard
An independent Evaluator Agent grades both sides strictly on merit. Every critique includes a clickable **`Turn #`** badge that opens the **Transcript Reference Drawer** to the exact spoken line.

| Evaluation Dimension | Max | Petitioner (Human) | Respondent (AI Counsel) | Evidence Link |
| :--- | :---: | :---: | :---: | :--- |
| **Legal Issue Framing & Relevancy** | 25 | 6 / 25 | 22 / 25 | `Turn 1` · `Turn 3 (Reprimand)` |
| **Statutory & Precedent Grounding** | 25 | 5 / 25 | 21 / 25 | `STAT-IT-69A` · `CASE-SHREYA-SINGHAL` |
| **Rebuttal & Responsiveness to Bench** | 25 | 3 / 25 | 20 / 25 | `Turn 3` · `Turn 5 (Conceded Floor)` |
| **Courtroom Decorum & Advocacy** | 25 | 5 / 25 | 19 / 25 | `Turn 3 (Frivolous Submission)` |
| **TOTAL SCORE** | **100** | **19 / 100** | **82 / 100** | **Verdict: Petition Dismissed** |

> [!IMPORTANT]
> **Why This Matters:** Even when the human user makes a valid opening (`Turn 1`), a frivolous digression (`Turn 3`) and conceding the floor (`Turn 5`) are penalized transparently—proving the evaluator is grounded in the actual transcript rather than giving inflated participation scores.

---

## Core Features

* **Real-Time Voice & Text Courtroom:** Push-to-talk Indian-English STT (`Deepgram nova-3`, `en-IN`) with automatic WAV packaging, low-latency TTS (`ElevenLabs` / `Deepgram Aura-2` with browser `en-IN` fallback), and audio-synced speaker spotlighting.
* **Anti-Hallucination Citation Verifier:** Deterministically checks spoken and written statute/case citations against verified Indian legal authorities. Fabricated sections trigger an immediate red flag on stage and a live Bench reprimand.
* **Reactive (Non-Scripted) Bench & Opposing Counsel:** Opposing Counsel directly confronts the user's latest statement before advancing her legal argument; the Judge dynamically injects a **`BENCH REPRIMAND`** on unverified laws or frivolous submissions.
* **Audio-Synced Progressive Transcript:** Future AI turns stay hidden from the Courtroom Transcript until playback begins, preventing early leaks.
* **Deliberation Overlay & Synthesized Courtroom SFX:** Dark-glass deliberation state while auditing, plus zero-dependency Web Audio API gavel knocks and tactile floor cues.
* **Resilient Multi-Provider LLM Router:** Automatic fallback chain (`Gemini` → `Groq` → `OpenRouter`) with per-call timeouts and a session circuit breaker so live hearings never stall on rate limits.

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

* **Backend (FastAPI Cloud / Render / Docker):**
  * **FastAPI Cloud:** Ensure `fastapi[standard]` is in `backend/requirements.txt`, run `fastapi deploy` from `backend/`, import `.env` secrets in the dashboard, and set `BACKEND_CORS_ORIGINS` to your deployed frontend URL.
  * **Docker / Render:** Run `uvicorn app.main:app --host 0.0.0.0 --port $PORT` with the same environment variables.
* **Frontend (Vercel):** Set Root Directory to `frontend`, Framework Preset to `Vite`, include `frontend/vercel.json` for SPA routing, and set `VITE_API_BASE_URL` (`https://...`) and `VITE_WS_BASE_URL` (`wss://...`).

---

## License

Built for hackathon demonstration and educational practice. Legal simulations are for training purposes and do not constitute formal legal advice.
