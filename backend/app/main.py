from __future__ import annotations

from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.api.evaluations import router as evaluations_router
from app.api.hearings import router as hearings_router
from app.config import settings
from app.legal_research.case_loader import case_loader, load_legal_corpus
from app.legal_research.citation_verifier import CitationVerificationResult, verify_citations
from app.legal_research.vector_store import RetrievedLegalSource, tier2_store
from app.models.case import MootCase
from app.voice.precache_fillers import list_filler_clip_urls
from app.voice.stt_service import stt_service
from app.voice.tts_router import tts_router


app = FastAPI(
    title="AI Moot Court API",
    version="0.5.0",
    description="Voice-first Indian Law Moot Court advocacy training platform (Backend API).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure audio cache & optional docs directories exist
settings.audio_cache_dir.mkdir(parents=True, exist_ok=True)
app.mount(
    "/static/audio_cache",
    StaticFiles(directory=str(settings.audio_cache_dir)),
    name="audio_cache",
)
settings.docs_dir.mkdir(parents=True, exist_ok=True)
app.mount(
    "/static/docs",
    StaticFiles(directory=str(settings.docs_dir)),
    name="case_docs",
)

app.include_router(hearings_router)
app.include_router(evaluations_router)


class CitationCheckRequest(BaseModel):
    case_id: str
    text: str


class LegalSearchRequest(BaseModel):
    query: str
    top_k: int = 3


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "phase": 6,
        "use_local_db": settings.use_local_db,
        "gemini_configured": settings.has_gemini_key,
        "groq_configured": settings.has_groq_key,
        "openrouter_configured": settings.has_openrouter_key,
        "secondary_llm_configured": settings.has_secondary_llm_key,
        "elevenlabs_enabled": settings.has_elevenlabs_key,
        "disable_elevenlabs": settings.disable_elevenlabs,
        "deepgram_configured": settings.has_deepgram_key,
        "cases_loaded": len(case_loader.list_cases()),
        "models": {
            "judge": settings.judge_model,
            "advocate": settings.advocate_model,
            "fallback": settings.fallback_model,
            "groq": settings.groq_model,
            "openrouter": settings.openrouter_model,
            "stt": settings.stt_model,
            "stt_fallback": settings.stt_fallback_model,
            "tts": settings.tts_model,
            "embedding": settings.embedding_model,
        },
    }


@app.get("/api/voice/fillers")
def get_voice_fillers() -> dict:
    return {"fillers": list_filler_clip_urls()}


@app.get("/api/voice/status")
def get_voice_status() -> dict:
    return {
        "tts": tts_router.status_snapshot(),
        "stt": stt_service.status_snapshot(),
    }


@app.get("/api/cases", response_model=List[MootCase])
def list_cases() -> List[MootCase]:
    return case_loader.list_cases()


@app.get("/api/cases/{case_id}", response_model=MootCase)
def get_case(case_id: str) -> MootCase:
    case = case_loader.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    return case


@app.get("/api/cases/{case_id}/docs")
def list_case_docs(case_id: str) -> dict:
    case = case_loader.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    docs = []
    if settings.docs_dir.exists():
        for pdf in sorted(settings.docs_dir.glob("*.pdf")):
            if case_id in pdf.stem or pdf.stem.startswith("general"):
                docs.append({"filename": pdf.name, "url": f"/static/docs/{pdf.name}"})
    return {"docs": docs}


@app.post("/api/legal/verify-citations", response_model=CitationVerificationResult)
def verify_turn_citations(payload: CitationCheckRequest) -> CitationVerificationResult:
    case = case_loader.get_case(payload.case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{payload.case_id}' not found.")
    corpus = load_legal_corpus()
    return verify_citations(payload.text, case.legal_sources, corpus_sources=corpus)


@app.post("/api/legal/search", response_model=List[RetrievedLegalSource])
def search_legal_corpus(payload: LegalSearchRequest) -> List[RetrievedLegalSource]:
    return tier2_store.search(payload.query, top_k=payload.top_k)
