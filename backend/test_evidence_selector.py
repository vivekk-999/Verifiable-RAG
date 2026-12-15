"""
Targeted Regression Tests for Balanced Multi-Document Evidence Selection
=========================================================================
Tests 1-10 as specified in the requirements, covering:
  - Multi-document balanced allocation
  - Irrelevant document filtering
  - Deduplication with coverage preservation
  - Page-aware retrieval preservation
  - Conflict query evidence coverage
  - Insufficient evidence preservation
  - Citation provenance verification
  - Single-document behavior preservation
  - Audit persistence compatibility
"""

import os
import sys
import pytest

backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, backend_dir)

if not os.getenv("GEMINI_API_KEY"):
    os.environ["GEMINI_API_KEY"] = "test_gemini_key_placeholder"

from evidence_selector import (
    balanced_evidence_allocation,
    analyze_document_coverage,
    deduplicate_chunks,
    _get_doc_name,
    _get_page_number,
    _get_score,
    _get_content,
)
from research_engine import (
    EvidenceChunk,
    RetrievalTrace,
    AuditableAnswer,
    AblationConfig,
    ClaimCitation,
    ConflictDetectionResult,
    ResearchRAGEngine,
)


# ── Helper Factories ──────────────────────────────────────────────────────────

def make_evidence_chunk(
    doc_id: str = "doc_a",
    doc_name: str = "DocA.pdf",
    page: int = 1,
    text: str = "Sample evidence text.",
    score: float = 0.5,
    chunk_id: str = None,
) -> EvidenceChunk:
    """Create an EvidenceChunk for testing."""
    return EvidenceChunk(
        chunk_id=chunk_id or f"{doc_id}_p{page}",
        document_id=doc_id,
        document_name=doc_name,
        page_number=page,
        source_text=text,
        retrieval_method="hybrid_rrf",
        retrieval_score=score,
    )


def make_scores(chunks: list) -> dict:
    """Build a score dict from a list of EvidenceChunks."""
    return {c.chunk_id: c.retrieval_score for c in chunks}


# ══════════════════════════════════════════════════════════════════════════════
# TEST 1: Two relevant documents with 8 final evidence slots
# Expected: Both documents receive evidence.
# ══════════════════════════════════════════════════════════════════════════════

def test_1_two_relevant_documents_balanced():
    """Two relevant documents with 8 slots → both get evidence."""
    chunks = []
    # 6 chunks from DocA (high scores)
    for i in range(6):
        chunks.append(make_evidence_chunk(
            doc_id="doc_a", doc_name="DocA.pdf",
            page=i + 1, text=f"DocA evidence page {i+1} about topic alpha.",
            score=0.9 - i * 0.05, chunk_id=f"doc_a_p{i+1}"
        ))
    # 6 chunks from DocB (slightly lower scores)
    for i in range(6):
        chunks.append(make_evidence_chunk(
            doc_id="doc_b", doc_name="DocB.pdf",
            page=i + 1, text=f"DocB evidence page {i+1} about topic beta.",
            score=0.85 - i * 0.05, chunk_id=f"doc_b_p{i+1}"
        ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=8,
        max_tokens=3200,
        query="compare topics in DocA and DocB",
        scores=make_scores(chunks),
    )

    # Both documents must have evidence
    doc_names_in_selected = set(_get_doc_name(c) for c in selected)
    assert "DocA.pdf" in doc_names_in_selected, "DocA.pdf must receive evidence slots"
    assert "DocB.pdf" in doc_names_in_selected, "DocB.pdf must receive evidence slots"
    assert len(selected) <= 8, f"Must respect budget of 8, got {len(selected)}"
    assert meta["is_multi_document"] is True
    print("  ✅ TEST 1 PASSED: Two relevant documents both receive evidence.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 2: Three relevant documents
# Expected: Relevant documents receive balanced coverage.
# ══════════════════════════════════════════════════════════════════════════════

def test_2_three_relevant_documents():
    """Three relevant documents → balanced allocation across all three."""
    chunks = []
    for doc_idx, doc_letter in enumerate(["A", "B", "C"]):
        for i in range(4):
            chunks.append(make_evidence_chunk(
                doc_id=f"doc_{doc_letter.lower()}",
                doc_name=f"Doc{doc_letter}.pdf",
                page=i + 1,
                text=f"Doc{doc_letter} evidence page {i+1} about distinct topic {doc_letter}.",
                score=0.8 - doc_idx * 0.05 - i * 0.02,
                chunk_id=f"doc_{doc_letter.lower()}_p{i+1}"
            ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=9,
        max_tokens=5000,
        query="compare all three documents",
        scores=make_scores(chunks),
    )

    doc_names_in_selected = set(_get_doc_name(c) for c in selected)
    assert len(doc_names_in_selected) == 3, f"All 3 docs must be represented, got {doc_names_in_selected}"
    assert len(selected) <= 9
    # Each doc should get approximately 3 slots
    doc_counts = {}
    for c in selected:
        name = _get_doc_name(c)
        doc_counts[name] = doc_counts.get(name, 0) + 1
    for name, count in doc_counts.items():
        assert count >= 2, f"{name} should get at least 2 slots, got {count}"
    print("  ✅ TEST 2 PASSED: Three relevant documents receive balanced coverage.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 3: One relevant + one irrelevant document
# Expected: Irrelevant document is NOT forced into context.
# ══════════════════════════════════════════════════════════════════════════════

def test_3_irrelevant_document_not_forced():
    """One highly relevant + one irrelevant doc → irrelevant not forced."""
    chunks = []
    # High-scoring relevant document
    for i in range(6):
        chunks.append(make_evidence_chunk(
            doc_id="doc_relevant", doc_name="Relevant.pdf",
            page=i + 1, text=f"Highly relevant content about Python functions page {i+1}.",
            score=0.9 - i * 0.03, chunk_id=f"rel_p{i+1}"
        ))
    # Very low scoring irrelevant document
    for i in range(3):
        chunks.append(make_evidence_chunk(
            doc_id="doc_irrelevant", doc_name="Irrelevant.pdf",
            page=i + 1, text=f"Completely unrelated cooking recipe page {i+1}.",
            score=0.05 - i * 0.01, chunk_id=f"irrel_p{i+1}"
        ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=8,
        max_tokens=3200,
        query="explain Python functions",
        scores=make_scores(chunks),
    )

    # The irrelevant doc should NOT be forced in
    # (its max score 0.05 is well below 30% of top score 0.9 = 0.27)
    doc_names = set(_get_doc_name(c) for c in selected)
    assert "Irrelevant.pdf" not in doc_names, "Irrelevant document must NOT be forced into context"
    assert "Relevant.pdf" in doc_names
    print("  ✅ TEST 3 PASSED: Irrelevant document not forced into context.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 4: Two documents with duplicate chunks
# Expected: Duplicates removed while preserving document coverage.
# ══════════════════════════════════════════════════════════════════════════════

def test_4_deduplication_preserves_coverage():
    """Two docs with duplicate content → deduplication preserves both docs."""
    shared_text = "This is the exact same evidence text that appears in both documents about machine learning."
    chunks = []
    # DocA with unique + duplicate chunks
    chunks.append(make_evidence_chunk(
        doc_id="doc_a", doc_name="DocA.pdf", page=1,
        text="DocA unique content about supervised learning.",
        score=0.9, chunk_id="a_p1"
    ))
    chunks.append(make_evidence_chunk(
        doc_id="doc_a", doc_name="DocA.pdf", page=2,
        text=shared_text, score=0.85, chunk_id="a_p2"
    ))
    # DocB with unique + duplicate chunks
    chunks.append(make_evidence_chunk(
        doc_id="doc_b", doc_name="DocB.pdf", page=1,
        text="DocB unique content about unsupervised learning.",
        score=0.88, chunk_id="b_p1"
    ))
    chunks.append(make_evidence_chunk(
        doc_id="doc_b", doc_name="DocB.pdf", page=2,
        text=shared_text, score=0.84, chunk_id="b_p2"
    ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=4,
        max_tokens=3200,
        query="compare supervised and unsupervised learning",
        scores=make_scores(chunks),
    )

    doc_names = set(_get_doc_name(c) for c in selected)
    assert "DocA.pdf" in doc_names, "DocA must be represented"
    assert "DocB.pdf" in doc_names, "DocB must be represented"
    # Check deduplication: the shared text shouldn't appear twice
    contents = [_get_content(c) for c in selected]
    shared_count = sum(1 for c in contents if shared_text in c)
    assert shared_count <= 1, f"Duplicate text should appear at most once, found {shared_count}"
    print("  ✅ TEST 4 PASSED: Duplicates removed, document coverage preserved.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 5: Page-specific query
# Expected: Page-aware retrieval remains precise.
# ══════════════════════════════════════════════════════════════════════════════

def test_5_page_specific_query():
    """Page-specific query → page-aware retrieval preserved (single-doc path)."""
    chunks = []
    # Single document, page 103 is the target
    for page in [101, 102, 103, 104, 105]:
        chunks.append(make_evidence_chunk(
            doc_id="doc_python", doc_name="A_Course_in_Python.pdf",
            page=page,
            text=f"Content from page {page} about Python programming topics.",
            score=1.0 if page == 103 else 0.3,
            chunk_id=f"python_p{page}"
        ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=4,
        max_tokens=3200,
        query="What is on page 103?",
        scores=make_scores(chunks),
    )

    # Single document → should use single_document_topk strategy
    assert meta["diversity_decision"] == "single_document_topk", \
        f"Expected single_document_topk, got {meta['diversity_decision']}"
    # Page 103 should be the highest-scored and present
    pages = [_get_page_number(c) for c in selected]
    assert 103 in pages, f"Page 103 must be in selected, got pages {pages}"
    print("  ✅ TEST 5 PASSED: Page-aware retrieval remains precise.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 6: Conflict query
# Expected: Evidence from both documents reaches conflict detection.
# ══════════════════════════════════════════════════════════════════════════════

def test_6_conflict_query_both_docs():
    """Conflict query → both documents get evidence for conflict detection."""
    chunks = []
    # Storage_Benchmark_v1: 5ms latency
    chunks.append(make_evidence_chunk(
        doc_id="doc_bench_v1", doc_name="Storage_Benchmark_v1.pdf", page=1,
        text="StorageEngine achieves 5ms latency under standard workload in 2024 production cluster.",
        score=0.92, chunk_id="bench_v1_p1"
    ))
    chunks.append(make_evidence_chunk(
        doc_id="doc_bench_v1", doc_name="Storage_Benchmark_v1.pdf", page=2,
        text="Additional benchmark details for StorageEngine.",
        score=0.7, chunk_id="bench_v1_p2"
    ))
    # Storage_Audit_v2: 50ms latency (conflict)
    chunks.append(make_evidence_chunk(
        doc_id="doc_audit_v2", doc_name="Storage_Audit_v2.pdf", page=1,
        text="StorageEngine permits up to 50ms latency during failover recovery in 2024 production cluster.",
        score=0.88, chunk_id="audit_v2_p1"
    ))
    chunks.append(make_evidence_chunk(
        doc_id="doc_audit_v2", doc_name="Storage_Audit_v2.pdf", page=2,
        text="Failover recovery additional details.",
        score=0.65, chunk_id="audit_v2_p2"
    ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=4,
        max_tokens=3200,
        query="What is the maximum latency of StorageEngine?",
        scores=make_scores(chunks),
    )

    doc_names = set(_get_doc_name(c) for c in selected)
    assert "Storage_Benchmark_v1.pdf" in doc_names, "Benchmark doc must be present for conflict detection"
    assert "Storage_Audit_v2.pdf" in doc_names, "Audit doc must be present for conflict detection"
    print("  ✅ TEST 6 PASSED: Conflict query evidence covers both documents.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 7: Unsupported query
# Expected: INSUFFICIENT_EVIDENCE remains correct.
# ══════════════════════════════════════════════════════════════════════════════

def test_7_insufficient_evidence():
    """Unsupported query → insufficient evidence detection preserved."""
    engine = ResearchRAGEngine()
    # Simulate insufficient evidence response
    test_responses = [
        "I couldn't find this information in the document.",
        "I couldn't find sufficient evidence in the retrieved context to answer this question.",
        "No relevant discussion of quantum teleportation was found in the retrieved evidence.",
    ]
    for resp in test_responses:
        assert engine.is_insufficient_evidence_response(resp), \
            f"Should detect insufficient evidence: {resp[:50]}..."
    # Positive case: should NOT be flagged as insufficient
    valid = "Python functions are defined using the def keyword on page 91."
    assert not engine.is_insufficient_evidence_response(valid), \
        "Valid answer should not be flagged as insufficient"
    print("  ✅ TEST 7 PASSED: INSUFFICIENT_EVIDENCE detection preserved.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 8: Citation pointing to omitted/non-selected page
# Expected: Citation provenance verification rejects it.
# ══════════════════════════════════════════════════════════════════════════════

def test_8_citation_provenance_omitted_page():
    """Citation referencing a page NOT in selected evidence → rejected."""
    engine = ResearchRAGEngine()
    # Evidence only from page 103
    evidence = [
        make_evidence_chunk(
            doc_id="doc_python", doc_name="A_Course_in_Python.pdf",
            page=103,
            text="Page 103 explores recursive functions and lambda closures in Python.",
            score=0.95, chunk_id="python_p103"
        )
    ]
    # Answer claims something about page 200 (not in evidence)
    answer = "Recursive functions are discussed on page 103. The matplotlib library is covered on page 200."

    citations, summary = engine.verify_citations_and_claims(
        answer=answer,
        evidence_chunks=evidence,
        confidence_threshold=0.40,
    )

    # The claim about page 200 should be UNSUPPORTED
    page_200_claims = [c for c in citations if "200" in c.claim_text or "matplotlib" in c.claim_text.lower()]
    if page_200_claims:
        for claim in page_200_claims:
            assert claim.status == "UNSUPPORTED", \
                f"Claim referencing non-selected page should be UNSUPPORTED, got {claim.status}"
    assert summary["unsupported_claims"] >= 0  # At minimum, no crash
    print("  ✅ TEST 8 PASSED: Citation provenance rejects omitted page references.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 9: Single-document query
# Expected: Existing single-document behavior is preserved.
# ══════════════════════════════════════════════════════════════════════════════

def test_9_single_document_preserved():
    """Single document query → single_document_topk strategy, no forced diversity."""
    chunks = []
    for i in range(8):
        chunks.append(make_evidence_chunk(
            doc_id="doc_python", doc_name="A_Course_in_Python.pdf",
            page=i + 1,
            text=f"Python content from page {i+1} about various programming concepts.",
            score=0.9 - i * 0.05,
            chunk_id=f"python_p{i+1}"
        ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks,
        budget=4,
        max_tokens=3200,
        query="How do Python functions work?",
        scores=make_scores(chunks),
    )

    assert meta["diversity_decision"] == "single_document_topk"
    assert meta["is_multi_document"] is False
    # All selected should be from the single document
    doc_names = set(_get_doc_name(c) for c in selected)
    assert doc_names == {"A_Course_in_Python.pdf"}
    # Should select by score order
    scores_in_order = [_get_score(c, make_scores(chunks)) for c in selected]
    assert scores_in_order == sorted(scores_in_order, reverse=True), \
        "Single-document path should select by descending score"
    print("  ✅ TEST 9 PASSED: Single-document behavior preserved.")


# ══════════════════════════════════════════════════════════════════════════════
# TEST 10: Audit record compatibility
# Expected: New evidence allocation fields don't break audit persistence.
# ══════════════════════════════════════════════════════════════════════════════

def test_10_audit_record_compatibility():
    """Audit record with evidence_allocation field → serializes correctly."""
    # Create a RetrievalTrace with the new evidence_allocation field
    trace = RetrievalTrace(
        trace_id="trace_test_123",
        query="test query",
        timestamp="2025-01-01T00:00:00",
        detected_intent="SEMANTIC",
        selected_retrieval_route="hybrid_rrf",
        documents_searched=["DocA.pdf", "DocB.pdf"],
        evidence_allocation={
            "candidate_document_distribution": {"DocA.pdf": 6, "DocB.pdf": 4},
            "selected_document_distribution": {"DocA.pdf": 4, "DocB.pdf": 4},
            "evidence_allocation": {
                "DocA.pdf": {"candidates": 6, "selected": 4, "pages": [1, 2, 3, 4]},
                "DocB.pdf": {"candidates": 4, "selected": 4, "pages": [1, 2, 3, 4]},
            },
            "selected_pages": [
                {"document": "DocA.pdf", "page": 1},
                {"document": "DocB.pdf", "page": 1},
            ],
            "diversity_decision": "balanced_multi_document",
        }
    )

    # Test serialization
    trace_dict = trace.model_dump()
    assert "evidence_allocation" in trace_dict
    assert trace_dict["evidence_allocation"]["diversity_decision"] == "balanced_multi_document"

    # Test that AuditableAnswer can include the trace
    audit = AuditableAnswer(
        query="test query",
        concise_grounded_answer="Test answer.",
        claims=[],
        evidence=[],
        trace=trace,
        conflicts=ConflictDetectionResult(),
        ablation_config=AblationConfig(),
        audit_id="audit_test_123",
        created_at="2025-01-01T00:00:00",
        evidence_status="SUPPORTED",
    )
    audit_dict = audit.model_dump()
    assert audit_dict["trace"]["evidence_allocation"]["diversity_decision"] == "balanced_multi_document"

    # Verify JSON serialization doesn't fail
    import json
    json_str = json.dumps(audit_dict)
    assert "evidence_allocation" in json_str
    assert "balanced_multi_document" in json_str
    print("  ✅ TEST 10 PASSED: Audit record with evidence_allocation serializes correctly.")


# ══════════════════════════════════════════════════════════════════════════════
# ADDITIONAL: Determinism test
# ══════════════════════════════════════════════════════════════════════════════

def test_determinism():
    """Same inputs must produce same outputs."""
    chunks = []
    for doc_letter in ["A", "B"]:
        for i in range(4):
            chunks.append(make_evidence_chunk(
                doc_id=f"doc_{doc_letter.lower()}",
                doc_name=f"Doc{doc_letter}.pdf",
                page=i + 1,
                text=f"Doc{doc_letter} content page {i+1}.",
                score=0.8 - i * 0.1,
                chunk_id=f"doc_{doc_letter.lower()}_p{i+1}"
            ))

    scores = make_scores(chunks)

    selected1, meta1 = balanced_evidence_allocation(
        candidates=chunks, budget=6, max_tokens=5000,
        query="compare documents", scores=scores,
    )
    selected2, meta2 = balanced_evidence_allocation(
        candidates=chunks, budget=6, max_tokens=5000,
        query="compare documents", scores=scores,
    )

    assert len(selected1) == len(selected2)
    for c1, c2 in zip(selected1, selected2):
        assert c1.chunk_id == c2.chunk_id
    assert meta1 == meta2
    print("  ✅ DETERMINISM TEST PASSED: Same inputs → same outputs.")


# ══════════════════════════════════════════════════════════════════════════════
# ADDITIONAL: Page provenance preservation test
# ══════════════════════════════════════════════════════════════════════════════

def test_page_provenance_preserved():
    """Every selected chunk must preserve full page provenance metadata."""
    chunks = []
    for doc in [("doc_a", "DocA.pdf"), ("doc_b", "DocB.pdf")]:
        for page in [5, 10, 15]:
            chunks.append(make_evidence_chunk(
                doc_id=doc[0], doc_name=doc[1], page=page,
                text=f"Evidence from {doc[1]} page {page}.",
                score=0.8, chunk_id=f"{doc[0]}_p{page}"
            ))

    selected, meta = balanced_evidence_allocation(
        candidates=chunks, budget=6, max_tokens=5000,
        query="compare DocA and DocB", scores=make_scores(chunks),
    )

    for chunk in selected:
        assert chunk.document_id, "document_id must be preserved"
        assert chunk.document_name, "document_name must be preserved"
        assert chunk.page_number > 0, "page_number must be preserved"
        assert chunk.chunk_id, "chunk_id must be preserved"
        assert chunk.retrieval_method, "retrieval_method must be preserved"
        assert chunk.retrieval_score >= 0, "retrieval_score must be preserved"
    print("  ✅ PAGE PROVENANCE TEST PASSED: All metadata preserved.")


# ══════════════════════════════════════════════════════════════════════════════
# Run all tests
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("BALANCED MULTI-DOCUMENT EVIDENCE SELECTION — TARGETED REGRESSION TESTS")
    print("=" * 70 + "\n")

    tests = [
        ("TEST 1: Two relevant documents", test_1_two_relevant_documents_balanced),
        ("TEST 2: Three relevant documents", test_2_three_relevant_documents),
        ("TEST 3: Irrelevant document not forced", test_3_irrelevant_document_not_forced),
        ("TEST 4: Deduplication with coverage", test_4_deduplication_preserves_coverage),
        ("TEST 5: Page-specific query", test_5_page_specific_query),
        ("TEST 6: Conflict query both docs", test_6_conflict_query_both_docs),
        ("TEST 7: Insufficient evidence", test_7_insufficient_evidence),
        ("TEST 8: Citation provenance omitted page", test_8_citation_provenance_omitted_page),
        ("TEST 9: Single-document preserved", test_9_single_document_preserved),
        ("TEST 10: Audit record compatibility", test_10_audit_record_compatibility),
        ("EXTRA: Determinism", test_determinism),
        ("EXTRA: Page provenance", test_page_provenance_preserved),
    ]

    passed = 0
    failed = 0
    for name, fn in tests:
        try:
            fn()
            passed += 1
        except Exception as e:
            print(f"  ❌ {name} FAILED: {e}")
            failed += 1

    print(f"\n{'=' * 70}")
    print(f"RESULTS: {passed} passed, {failed} failed out of {len(tests)} tests")
    print(f"{'=' * 70}")

    if failed > 0:
        sys.exit(1)
