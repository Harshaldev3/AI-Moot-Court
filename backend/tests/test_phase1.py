from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.legal_research.case_loader import case_loader, load_legal_corpus
from app.legal_research.citation_verifier import verify_citations
from app.legal_research.vector_store import Tier2VectorStore
from app.llm_client import (
    GeminiClientWrapper,
    LLMQuotaOrRateLimitError,
    build_fallback_chain,
)
from app.main import app


client = TestClient(app)


def test_cases_load_cleanly_and_separate_facts_from_sources() -> None:
    case_loader.reload()
    cases = case_loader.list_cases()
    assert len(cases) == 2

    const_case = case_loader.get_case("const-art19-digital-speech")
    contract_case = case_loader.get_case("contract-ica-force-majeure")
    assert const_case is not None
    assert contract_case is not None

    # Verify strict separation & real seeded precedents
    assert len(const_case.fictional_facts) >= 5
    assert len(const_case.evidence) >= 4
    assert any("Shreya Singhal" in s.full_title for s in const_case.legal_sources)
    assert any("Article 19(1)(a)" in s.citation for s in const_case.legal_sources)
    assert all(s.verified for s in const_case.legal_sources)

    assert len(contract_case.fictional_facts) >= 5
    assert len(contract_case.evidence) >= 4
    assert any("Satyabrata Ghose" in s.full_title for s in contract_case.legal_sources)
    assert any("Section 56" in s.citation for s in contract_case.legal_sources)
    assert all(s.verified for s in contract_case.legal_sources)


def test_valid_constitutional_citations_pass() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    corpus = load_legal_corpus()

    text = (
        "My Lords, the blocking order under Section 69A of the IT Act violates "
        "Article 19(1)(a) and fails the Article 19(2) threshold laid down in "
        "Shreya Singhal v. Union of India and Anuradha Bhasin v. Union of India."
    )
    result = verify_citations(text, case.legal_sources, corpus_sources=corpus)

    assert result.has_unverified is False
    assert len(result.unverified_citations) == 0
    matched_citations = {v.canonical_citation for v in result.verified_citations}
    assert "Article 19(1)(a)" in matched_citations
    assert "Article 19(2)" in matched_citations
    assert "Section 69A, Information Technology Act, 2000" in matched_citations
    assert any("Shreya Singhal" in c for c in matched_citations)
    assert any("Anuradha Bhasin" in c for c in matched_citations)


def test_valid_contract_citations_pass() -> None:
    case = case_loader.get_case("contract-ica-force-majeure")
    assert case is not None

    text = (
        "Under Section 56 of the Indian Contract Act, 1872 and the ruling in "
        "Satyabrata Ghose v. Mugneeram Bangur, performance was frustrated. "
        "Even under Section 73, damages require mitigation as held in "
        "Energy Watchdog v. Central Electricity Regulatory Commission."
    )
    result = verify_citations(text, case.legal_sources)

    assert result.has_unverified is False
    matched_ids = {v.source_id for v in result.verified_citations}
    assert "STAT-ICA-56" in matched_ids
    assert "STAT-ICA-73" in matched_ids
    assert "CASE-SATYABRATA-GHOSE" in matched_ids
    assert "CASE-ENERGY-WATCHDOG" in matched_ids


def test_fake_and_invented_citations_are_flagged() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    corpus = load_legal_corpus()

    text = (
        "My Lords, under Section 999 of IPC and Article 412, as held in "
        "Ramesh Fake v. State of Mars, this court must quash the order."
    )
    result = verify_citations(text, case.legal_sources, corpus_sources=corpus)

    assert result.has_unverified is True
    assert len(result.unverified_citations) == 3
    flagged_text = " ".join(u.raw_text for u in result.unverified_citations)
    assert "999" in flagged_text
    assert "412" in flagged_text
    assert "Ramesh Fake" in flagged_text
    assert "CITATION VERIFIER ALERT" in result.judge_context_flag


def test_cross_statute_conflict_is_flagged() -> None:
    case = case_loader.get_case("contract-ica-force-majeure")
    assert case is not None

    # Section 56 exists in Indian Contract Act, NOT IPC
    result = verify_citations("We invoke Section 56 of IPC here.", case.legal_sources)
    assert result.has_unverified is True
    assert any("56" in u.raw_text for u in result.unverified_citations)


def test_fuzzy_match_handles_minor_stt_typo() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None

    # Minor typo typical of live speech-to-text
    result = verify_citations(
        "We rely on Shreya Singal v. Union of India.",
        case.legal_sources,
    )
    assert result.has_unverified is False
    assert result.verified_citations[0].match_method == "fuzzy"
    assert "Shreya Singhal" in result.verified_citations[0].canonical_citation


def test_tier2_corpus_verification_and_retrieval() -> None:
    case = case_loader.get_case("const-art19-digital-speech")
    assert case is not None
    corpus = load_legal_corpus()

    # Maneka Gandhi is in Tier-2 corpus, not Tier-1 case pack
    result = verify_citations(
        "As held in Maneka Gandhi v. Union of India, procedure must be fair.",
        case.legal_sources,
        corpus_sources=corpus,
    )
    assert result.has_unverified is False
    assert result.verified_citations[0].source_id == "CORPUS-CASE-MANEKA-GANDHI"

    store = Tier2VectorStore(sources=corpus)
    hits = store.search("minor contract void ab initio Section 11", top_k=2)
    assert len(hits) >= 1
    assert any("Mohori Bibee" in h.source.full_title for h in hits)


def test_llm_fallback_chain_on_429() -> None:
    chain = build_fallback_chain(settings.judge_model)
    assert chain == [settings.judge_model, settings.advocate_model, settings.fallback_model]

    wrapper = GeminiClientWrapper(api_key="test-dummy-key")
    attempts: list[str] = []

    def fake_call(model: str) -> str:
        attempts.append(model)
        if model != settings.fallback_model:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
        return "ok-from-fallback"

    result, model_used, used_fallback = wrapper._run_with_fallback(
        settings.judge_model,
        fake_call,
        max_retries_per_model=1,
        base_delay_seconds=0.0,
    )
    assert result == "ok-from-fallback"
    assert model_used == settings.fallback_model
    assert used_fallback is True
    assert attempts == chain

    def always_429(model: str) -> str:
        raise RuntimeError("429 RESOURCE_EXHAUSTED")

    with pytest.raises(LLMQuotaOrRateLimitError):
        wrapper._run_with_fallback(
            settings.judge_model,
            always_429,
            max_retries_per_model=1,
            base_delay_seconds=0.0,
        )


def test_fastapi_phase1_endpoints() -> None:
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["cases_loaded"] == 2

    list_resp = client.get("/api/cases")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 2

    verify_resp = client.post(
        "/api/legal/verify-citations",
        json={
            "case_id": "const-art19-digital-speech",
            "text": "Counsel relies on Article 19(1)(a) and Section 999 of IPC.",
        },
    )
    assert verify_resp.status_code == 200
    data = verify_resp.json()
    assert data["has_unverified"] is True
    assert len(data["verified_citations"]) == 1
    assert len(data["unverified_citations"]) == 1
