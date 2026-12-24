from __future__ import annotations

import base64
import logging
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.agents.advocate_agent import AdvocateAgent, AdvocateTurn, advocate_agent
from app.agents.judge_agent import JudgeAgent, JudgeDecision, judge_agent
from app.courtroom.evaluation_store import evaluation_store
from app.courtroom.session_store import SessionStore, session_store
from app.courtroom.state_machine import (
    HearingSession,
    HearingStage,
    HearingStateMachine,
    InvalidTurnOrderError,
    PrepBrief,
    Side,
    TranscriptTurn,
    opposite_side,
)
from app.legal_research.case_loader import case_loader, load_legal_corpus
from app.legal_research.citation_verifier import verify_citations
from app.voice.precache_fillers import list_filler_clip_urls
from app.voice.stt_service import (
    STTService,
    USER_FRIENDLY_STT_ERROR,
    build_case_vocabulary,
    stt_service,
)
from app.voice.tts_router import TTSRouter, VoiceRole, tts_router

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/hearings", tags=["hearings"])


class StartHearingRequest(BaseModel):
    case_id: str
    human_side: Side
    prep_brief: Optional[PrepBrief] = None


class SubmitTurnRequest(BaseModel):
    text: str = Field(..., min_length=1)


class ConnectionManager:
    """Tracks active WebSocket connections per hearing session."""

    def __init__(self) -> None:
        self._connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.setdefault(session_id, []).append(ws)

    def disconnect(self, session_id: str, ws: WebSocket) -> None:
        conns = self._connections.get(session_id, [])
        if ws in conns:
            conns.remove(ws)
        if not conns and session_id in self._connections:
            del self._connections[session_id]

    async def broadcast(self, session_id: str, event: Dict[str, Any]) -> None:
        conns = list(self._connections.get(session_id, []))
        dead: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(session_id, ws)


ws_manager = ConnectionManager()


def _record_provider_status(session: HearingSession, role: str, router_res: Dict[str, Any]) -> None:
    session.provider_status[role] = {
        "provider_used": router_res.get("provider_used", "gemini"),
        "model_used": router_res.get("model_used", ""),
        "fallback_triggered": bool(router_res.get("fallback_triggered", False)),
        "rate_limit_events": list(router_res.get("rate_limit_events", [])),
    }


_OFF_TOPIC_MARKERS = (
    "hotel",
    "booking",
    "free room",
    "oral health",
    "toothbrush",
    "toothpaste",
    "dentist",
    "pizza",
    "burger",
    "restaurant",
    "cricket",
    "football",
    "movie",
    "netflix",
    "vacation",
    "flight ticket",
    "recipe",
    "grocery",
    "haircut",
    "weather",
    "dating",
    "girlfriend",
    "boyfriend",
    "video game",
)


def _is_likely_off_topic(text: str) -> bool:
    """Fast deterministic detector for blatantly frivolous/off-topic courtroom statements."""
    lower = (text or "").lower()
    return any(marker in lower for marker in _OFF_TOPIC_MARKERS)


def _process_human_turn(
    session: HearingSession,
    text: str,
    *,
    store: SessionStore,
    judge: JudgeAgent,
    advocate: AdvocateAgent,
) -> tuple[List[TranscriptTurn], List[Dict[str, Any]]]:
    """Execute deterministic state transitions and AI agent responses for one human submission."""
    case = case_loader.get_case(session.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{session.case_id}' not found.")

    HearingStateMachine.assert_stage_allows_human_turn(session)

    new_turns: List[TranscriptTurn] = []
    events: List[Dict[str, Any]] = []

    corpus = load_legal_corpus()
    verification = verify_citations(text, case.legal_sources, corpus_sources=corpus)
    flagged = [u.raw_text for u in verification.unverified_citations]
    verified_refs = [v.canonical_citation for v in verification.verified_citations]

    human_turn = HearingStateMachine.append_turn(
        session,
        speaker="human",
        side=session.human_side,
        text=text.strip(),
        cited_sources=verified_refs,
        flagged_citations=flagged,
        metadata={"citation_verifier_flag": verification.judge_context_flag},
    )
    new_turns.append(human_turn)
    events.append({"type": "turn_update", "turn": human_turn.model_dump()})

    def emit_stage_change(stage: HearingStage) -> None:
        events.append(
            {
                "type": "stage_change",
                "current_stage": stage.value,
                "stage_label": session.current_stage_config.label,
                "active_speaker": "human" if session.awaiting_human_answer else session.current_stage_config.speaker,
            }
        )

    def run_advocate(judge_question: Optional[str] = None) -> TranscriptTurn:
        adv_res = advocate.generate_turn(
            case=case,
            ai_side=session.ai_side,
            stage=session.current_stage,
            transcript=session.transcript,
            judge_question=judge_question,
        )
        _record_provider_status(session, "advocate", adv_res)
        adv_turn_data: AdvocateTurn = adv_res["data"]
        t = HearingStateMachine.append_turn(
            session,
            speaker="ai_advocate",
            side=session.ai_side,
            text=adv_turn_data.spoken_argument,
            cited_sources=adv_turn_data.cited_sources,
            metadata={
                "central_counterclaim": adv_turn_data.central_counterclaim,
                "model_used": adv_res["model_used"],
                "fallback_triggered": adv_res["fallback_triggered"],
            },
        )
        new_turns.append(t)
        events.append({"type": "turn_update", "turn": t.model_dump()})
        return t

    def run_judge(speaker_side: Side, latest_text: str, verification_override=None) -> tuple[TranscriptTurn, JudgeDecision]:
        allow_followup = HearingStateMachine.can_judge_followup(session)
        judge_res = judge.evaluate_turn(
            case=case,
            stage=session.current_stage,
            speaker_side=speaker_side,
            latest_argument=latest_text,
            transcript=session.transcript,
            allow_followup=allow_followup,
            verification_override=verification_override,
        )
        _record_provider_status(session, "judge", judge_res)
        decision: JudgeDecision = judge_res["data"]
        t = HearingStateMachine.append_turn(
            session,
            speaker="ai_judge",
            text=decision.spoken_response,
            flagged_citations=decision.flagged_citations,
            intervention_type=decision.intervention_type,
            metadata={
                "needs_followup": decision.needs_followup,
                "model_used": judge_res["model_used"],
                "fallback_triggered": judge_res["fallback_triggered"],
            },
        )
        new_turns.append(t)
        events.append({"type": "turn_update", "turn": t.model_dump()})
        return t, decision

    stage = session.current_stage
    needs_bench_reprimand = (
        verification.has_unverified or _is_likely_off_topic(text)
    )

    if stage == HearingStage.OPENING_HUMAN:
        if needs_bench_reprimand and HearingStateMachine.can_judge_interrupt(session, stage):
            HearingStateMachine.record_judge_interruption(session, stage)
            run_judge(session.human_side, text, verification_override=verification)
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> OPENING_AI
        run_advocate()
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> MAIN_HUMAN

    elif stage == HearingStage.MAIN_HUMAN:
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> JUDICIAL_QUESTION_HUMAN
        HearingStateMachine.record_judge_interruption(session)
        run_judge(session.human_side, text, verification_override=verification)
        session.awaiting_human_answer = True
        emit_stage_change(session.current_stage)

    elif stage == HearingStage.JUDICIAL_QUESTION_HUMAN:
        # Human just answered the Bench's question. Advance deterministically.
        session.awaiting_human_answer = False
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> MAIN_AI
        ai_main = run_advocate()

        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> JUDICIAL_QUESTION_AI
        HearingStateMachine.record_judge_interruption(session)
        _, judge_ai_decision = run_judge(session.ai_side, ai_main.text)
        run_advocate(judge_question=judge_ai_decision.spoken_response)

        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> REBUTTAL_HUMAN

    elif stage == HearingStage.REBUTTAL_HUMAN:
        if needs_bench_reprimand and HearingStateMachine.can_judge_interrupt(session, stage):
            HearingStateMachine.record_judge_interruption(session, stage)
            run_judge(session.human_side, text, verification_override=verification)
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> REBUTTAL_AI
        run_advocate()
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> CLOSING_HUMAN

    elif stage == HearingStage.CLOSING_HUMAN:
        if needs_bench_reprimand and HearingStateMachine.can_judge_interrupt(session, stage):
            HearingStateMachine.record_judge_interruption(session, stage)
            run_judge(session.human_side, text, verification_override=verification)
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> CLOSING_AI
        run_advocate()
        emit_stage_change(HearingStateMachine.advance_stage(session))  # -> COMPLETED

    store.save(session)
    events.append({"type": "provider_status", "provider_status": session.provider_status})
    return new_turns, events


@router.get("")
def list_hearings() -> Dict[str, Any]:
    """List recent hearing sessions for the Practice Dashboard."""
    sessions = session_store.list_sessions()
    items: List[Dict[str, Any]] = []
    for s in sessions[:25]:
        case = case_loader.get_case(s.case_id)
        eval_report = evaluation_store.get(s.session_id)
        items.append(
            {
                "session_id": s.session_id,
                "case_id": s.case_id,
                "case_title": case.short_title if case else s.case_id,
                "domain": case.domain if case else "",
                "human_side": s.human_side,
                "current_stage": s.current_stage.value,
                "stage_label": s.current_stage_config.label,
                "is_completed": s.is_completed,
                "turn_count": len(s.transcript),
                "has_evaluation": eval_report is not None,
                "user_total_score": eval_report.advocacy_report.user_total_score if eval_report else None,
                "winning_party": eval_report.judgment.winning_party if eval_report else None,
                "updated_at": s.updated_at,
            }
        )
    return {"sessions": items}


@router.post("/start")
def start_hearing(payload: StartHearingRequest) -> Dict[str, Any]:
    case = case_loader.get_case(payload.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{payload.case_id}' not found.")

    session_id = str(uuid.uuid4())
    ai_side = opposite_side(payload.human_side)
    session = HearingSession(
        session_id=session_id,
        case_id=payload.case_id,
        human_side=payload.human_side,
        ai_side=ai_side,
        prep_brief=payload.prep_brief,
    )
    session_store.save(session)
    return {
        "session_id": session_id,
        "state": session.public_snapshot(),
    }


@router.get("/{session_id}")
def get_hearing(session_id: str) -> Dict[str, Any]:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Hearing session '{session_id}' not found.")
    return session.public_snapshot()


@router.post("/{session_id}/turn")
async def submit_turn(session_id: str, payload: SubmitTurnRequest) -> Dict[str, Any]:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Hearing session '{session_id}' not found.")

    try:
        new_turns, events = _process_human_turn(
            session,
            payload.text,
            store=session_store,
            judge=judge_agent,
            advocate=advocate_agent,
        )
    except InvalidTurnOrderError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    for event in events:
        await ws_manager.broadcast(session_id, event)

    return {
        "session_id": session_id,
        "new_turns": [t.model_dump() for t in new_turns],
        "state": session.public_snapshot(),
        "provider_status": session.provider_status,
    }


@router.websocket("/{session_id}/ws")
async def hearing_websocket(ws: WebSocket, session_id: str) -> None:
    session = session_store.get(session_id)
    if session is None:
        await ws.close(code=4404, reason="Hearing session not found")
        return

    await ws_manager.connect(session_id, ws)
    try:
        await ws.send_json({"type": "state_sync", "state": session.public_snapshot()})
        while True:
            message = await ws.receive_json()
            msg_type = message.get("type")
            if msg_type == "submit_turn":
                text = (message.get("text") or "").strip()
                if not text:
                    await ws.send_json({"type": "error", "detail": "Turn text cannot be empty."})
                    continue
                current = session_store.get(session_id)
                if current is None:
                    await ws.send_json({"type": "error", "detail": "Session no longer exists."})
                    break
                try:
                    _, events = _process_human_turn(
                        current,
                        text,
                        store=session_store,
                        judge=judge_agent,
                        advocate=advocate_agent,
                    )
                except InvalidTurnOrderError as exc:
                    await ws.send_json({"type": "error", "detail": str(exc)})
                    continue
                for event in events:
                    await ws_manager.broadcast(session_id, event)
            elif msg_type == "ping":
                await ws.send_json({"type": "pong"})
            else:
                await ws.send_json({"type": "error", "detail": f"Unsupported event type: {msg_type}"})
    except WebSocketDisconnect:
        ws_manager.disconnect(session_id, ws)


@router.websocket("/{session_id}/audio-ws")
async def hearing_audio_websocket(ws: WebSocket, session_id: str) -> None:
    """Push-to-Talk WebSocket audio bridge.

    Supports manual Push-to-Talk protocol:
      - {"type": "take_floor"} -> opens PCM buffer & biases STT with case vocabulary
      - binary PCM frame OR {"type": "audio_chunk", "data": "<base64 pcm16>"}
      - {"type": "yield_floor", "text_override": "...optional..."} -> runs STT fallback chain,
        commits final transcript into Phase 2 hearing state machine, streams sentence-chunked
        TTS audio + provider_status back to the client.
    """
    session = session_store.get(session_id)
    if session is None:
        await ws.close(code=4404, reason="Hearing session not found")
        return

    await ws_manager.connect(session_id, ws)
    audio_buffer = bytearray()
    floor_active = False

    try:
        case = case_loader.get_case(session.case_id)
        vocab = build_case_vocabulary(case)
        await ws.send_json(
            {
                "type": "state_sync",
                "state": session.public_snapshot(),
                "filler_clips": list_filler_clip_urls(),
                "stt_vocabulary_count": len(vocab),
                "provider_status": {
                    "llm": session.provider_status,
                    "tts": tts_router.status_snapshot(),
                    "stt": stt_service.status_snapshot(),
                },
            }
        )

        while True:
            packet = await ws.receive()
            if packet.get("type") == "websocket.disconnect":
                break

            # Raw binary 16kHz PCM audio chunk
            raw_bytes = packet.get("bytes")
            if raw_bytes is not None:
                if floor_active:
                    audio_buffer.extend(raw_bytes)
                continue

            raw_text = packet.get("text")
            if not raw_text:
                continue

            import json as _json

            try:
                message = _json.loads(raw_text)
            except Exception:
                await ws.send_json({"type": "error", "detail": "Invalid JSON message."})
                continue

            msg_type = message.get("type")

            if msg_type == "ping":
                await ws.send_json({"type": "pong"})
                continue

            if msg_type == "take_floor":
                audio_buffer.clear()
                floor_active = True
                await ws.send_json(
                    {
                        "type": "floor_taken",
                        "activity": "activity_start",
                        "vocabulary_count": len(vocab),
                    }
                )
                continue

            if msg_type == "audio_chunk":
                b64 = message.get("data") or ""
                if b64:
                    try:
                        decoded = base64.b64decode(b64)
                        if floor_active:
                            audio_buffer.extend(decoded)
                    except Exception:
                        await ws.send_json({"type": "error", "detail": "Invalid base64 audio_chunk."})
                continue

            if msg_type == "yield_floor":
                turn_t0 = time.perf_counter()
                floor_active = False
                await ws.send_json({"type": "floor_yielded", "activity": "activity_end"})

                text_override = (message.get("text_override") or "").strip()
                stt_ms = 0
                stt_meta: Dict[str, Any]
                if text_override:
                    final_text = text_override
                    stt_meta = {
                        "provider_used": "text_fallback",
                        "fallback_triggered": False,
                        "vocabulary_count": len(vocab),
                        "stt_ms": 0,
                    }
                else:
                    async def _send_partial(partial_text: str) -> None:
                        await ws.send_json({"type": "partial_transcript", "text": partial_text})

                    try:
                        stt_res = await stt_service.transcribe_utterance(
                            bytes(audio_buffer),
                            case=case,
                            custom_vocabulary=vocab,
                            on_partial=_send_partial,
                        )
                    except Exception as exc:
                        logger.exception("Voice STT pipeline failed for session=%s: %s", session_id, exc)
                        await ws.send_json({"type": "error", "detail": USER_FRIENDLY_STT_ERROR})
                        audio_buffer.clear()
                        continue

                    final_text = (stt_res.get("transcript") or "").strip()
                    stt_ms = int(stt_res.get("stt_ms", 0))
                    stt_meta = {
                        "provider_used": stt_res.get("provider_used"),
                        "fallback_triggered": stt_res.get("fallback_triggered", False),
                        "vocabulary_count": stt_res.get("vocabulary_count", len(vocab)),
                        "stt_ms": stt_ms,
                    }
                audio_buffer.clear()

                if not final_text:
                    await ws.send_json({"type": "error", "detail": USER_FRIENDLY_STT_ERROR})
                    continue

                await ws.send_json(
                    {
                        "type": "final_transcript",
                        "text": final_text,
                        "stt": stt_meta,
                    }
                )

                current = session_store.get(session_id)
                if current is None:
                    await ws.send_json({"type": "error", "detail": "Session no longer exists."})
                    break

                current.provider_status["stt"] = stt_meta

                llm_t0 = time.perf_counter()
                try:
                    new_turns, events = _process_human_turn(
                        current,
                        final_text,
                        store=session_store,
                        judge=judge_agent,
                        advocate=advocate_agent,
                    )
                except InvalidTurnOrderError as exc:
                    await ws.send_json({"type": "error", "detail": str(exc)})
                    continue
                llm_ms = int((time.perf_counter() - llm_t0) * 1000)

                for event in events:
                    if event["type"] != "provider_status":
                        await ws_manager.broadcast(session_id, event)

                # Synthesize & return ordered audio_turns for EVERY generated AI turn (advocate AND judge)
                tts_t0 = time.perf_counter()
                last_tts_provider = "none"
                audio_turns_payload: List[Dict[str, Any]] = []
                for turn in new_turns:
                    if turn.speaker not in ("ai_judge", "ai_advocate"):
                        continue
                    voice_role: VoiceRole = "judge" if turn.speaker == "ai_judge" else "advocate"
                    turn_chunks: List[Dict[str, Any]] = []
                    turn_provider = "none"
                    turn_browser_fallback = True
                    for chunk in tts_router.synthesize_sentences(turn.text, role=voice_role):
                        last_tts_provider = chunk["provider_used"]
                        turn_provider = chunk["provider_used"]
                        if not chunk["fallback_to_browser"]:
                            turn_browser_fallback = False
                        audio_bytes = chunk.get("audio_bytes")
                        encoded = base64.b64encode(audio_bytes).decode("ascii") if audio_bytes else None
                        chunk_msg = {
                            "type": "audio_chunk",
                            "turn_id": turn.turn_id,
                            "speaker": turn.speaker,
                            "role": voice_role,
                            "full_text": turn.text,
                            "cited_sources": turn.cited_sources,
                            "sentence_index": chunk["sentence_index"],
                            "total_sentences": chunk["total_sentences"],
                            "text": chunk["text"],
                            "audio_base64": encoded,
                            "content_type": chunk["content_type"],
                            "provider_used": chunk["provider_used"],
                            "fallback_to_browser": chunk["fallback_to_browser"],
                        }
                        turn_chunks.append(chunk_msg)
                        await ws.send_json(chunk_msg)

                    audio_turns_payload.append(
                        {
                            "turn_id": turn.turn_id,
                            "speaker": turn.speaker,
                            "role": voice_role,
                            "text": turn.text,
                            "cited_sources": turn.cited_sources,
                            "flagged_citations": turn.flagged_citations,
                            "intervention_type": turn.intervention_type,
                            "provider_used": turn_provider,
                            "fallback_to_browser": turn_browser_fallback,
                            "chunks": len(turn_chunks),
                        }
                    )

                tts_ms = int((time.perf_counter() - tts_t0) * 1000)
                total_ms = int((time.perf_counter() - turn_t0) * 1000)
                timings = {
                    "stt_ms": stt_ms,
                    "llm_ms": llm_ms,
                    "tts_ms": tts_ms,
                    "total_ms": total_ms,
                    "stt_provider": stt_meta.get("provider_used"),
                    "tts_provider": last_tts_provider,
                    "llm_provider": current.provider_status.get("advocate", {}).get("provider_used")
                    or current.provider_status.get("judge", {}).get("provider_used"),
                }
                logger.info(
                    "Turn timings | session=%s stt_ms=%d llm_ms=%d tts_ms=%d total_ms=%d stt=%s llm=%s tts=%s",
                    session_id,
                    stt_ms,
                    llm_ms,
                    tts_ms,
                    total_ms,
                    timings["stt_provider"],
                    timings["llm_provider"],
                    last_tts_provider,
                )

                await ws.send_json(
                    {
                        "type": "audio_turns",
                        "responses": audio_turns_payload,
                        "timings": timings,
                    }
                )

                current.provider_status["tts"] = {
                    "last_provider_used": last_tts_provider,
                    **tts_router.status_snapshot(),
                }
                current.provider_status["timings"] = timings
                session_store.save(current)

                await ws_manager.broadcast(
                    session_id,
                    {
                        "type": "provider_status",
                        "provider_status": current.provider_status,
                    },
                )
                continue

            await ws.send_json({"type": "error", "detail": f"Unsupported audio-ws event type: {msg_type}"})

    except WebSocketDisconnect:
        ws_manager.disconnect(session_id, ws)
