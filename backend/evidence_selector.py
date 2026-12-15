"""
Balanced Multi-Document Evidence Selector
==========================================
Addresses the "multi-document evidence starvation" problem where globally pooled
Top-K selection allows one document to dominate the evidence context.

Pipeline position:
  BM25 + Dense → RRF → Candidate Pool → **Evidence Selector** → Final Evidence Context

Key properties:
  - Deterministic: same inputs → same outputs
  - Page-provenance preserving: never merges chunks across pages
  - Token-budget aware: respects MAX_RETRIEVED_CONTEXT_TOKENS
  - Adaptive: does NOT force irrelevant documents into context
  - Backward compatible: single-document queries behave identically
"""

import re
import math
from typing import List, Dict, Optional, Tuple, Any
from collections import defaultdict


def _get_doc_id(chunk: Any) -> str:
    """Extract canonical document identifier from a chunk (EvidenceChunk or Document)."""
    if hasattr(chunk, 'document_id'):
        return chunk.document_id or "unknown"
    if hasattr(chunk, 'metadata'):
        return (chunk.metadata.get("document_id")
                or chunk.metadata.get("source")
                or chunk.metadata.get("filename")
                or "unknown")
    return "unknown"


def _get_doc_name(chunk: Any) -> str:
    """Extract document name from a chunk."""
    if hasattr(chunk, 'document_name'):
        return chunk.document_name or "unknown"
    if hasattr(chunk, 'metadata'):
        return (chunk.metadata.get("source")
                or chunk.metadata.get("filename")
                or "unknown")
    return "unknown"


def _get_page_number(chunk: Any) -> int:
    """Extract page number from a chunk."""
    if hasattr(chunk, 'page_number'):
        return chunk.page_number or 0
    if hasattr(chunk, 'metadata'):
        return (chunk.metadata.get("page_number")
                or chunk.metadata.get("page")
                or 0)
    return 0


def _get_score(chunk: Any, scores: Optional[Dict[str, float]] = None) -> float:
    """Extract retrieval score from a chunk."""
    if hasattr(chunk, 'retrieval_score') and chunk.retrieval_score is not None:
        return float(chunk.retrieval_score)
    if hasattr(chunk, 'metadata') and isinstance(chunk.metadata, dict):
        if 'retrieval_score' in chunk.metadata and chunk.metadata['retrieval_score'] is not None:
            return float(chunk.metadata['retrieval_score'])
        if scores and 'chunk_id' in chunk.metadata:
            return float(scores.get(chunk.metadata['chunk_id'], 0.0))
    if scores and hasattr(chunk, 'chunk_id'):
        return float(scores.get(chunk.chunk_id, 0.0))
    return 0.0


def _get_content(chunk: Any) -> str:
    """Extract text content from a chunk."""
    if hasattr(chunk, 'source_text'):
        return chunk.source_text or ""
    if hasattr(chunk, 'page_content'):
        return chunk.page_content or ""
    return ""


def _normalize_for_dedup(text: str) -> str:
    """Normalize text by collapsing whitespace and lowercasing."""
    return re.sub(r'\s+', ' ', (text or '').strip().lower())


def _are_near_duplicates(text_a: str, text_b: str, similarity_threshold: float = 0.85) -> bool:
    """Determine if two text snippets are near-duplicates."""
    norm_a = _normalize_for_dedup(text_a)
    norm_b = _normalize_for_dedup(text_b)
    if not norm_a or not norm_b:
        return False
    # Exact normalized match
    if norm_a == norm_b:
        return True

    words_a = re.findall(r'\b\w+\b', norm_a)
    words_b = re.findall(r'\b\w+\b', norm_b)
    if not words_a or not words_b:
        return False

    # Short texts: only duplicate if word lists match exactly
    if len(words_a) <= 12 or len(words_b) <= 12:
        return words_a == words_b

    # Substring containment for long texts
    shorter_len = min(len(norm_a), len(norm_b))
    if shorter_len >= 80:
        if norm_a in norm_b or norm_b in norm_a:
            longer_len = max(len(norm_a), len(norm_b))
            if shorter_len / longer_len >= 0.85:
                return True

    # Word-level Jaccard similarity
    set_a = set(words_a)
    set_b = set(words_b)
    union_len = len(set_a | set_b)
    if union_len == 0:
        return False
    jaccard = len(set_a & set_b) / union_len
    return jaccard >= similarity_threshold


def _content_fingerprint(text: str) -> str:
    """Create a normalized fingerprint for near-duplicate detection."""
    return _normalize_for_dedup(text)[:300]


def _estimate_chunk_tokens(chunk: Any) -> int:
    """Estimate token count for a chunk including formatting overhead."""
    content = _get_content(chunk)
    doc_name = _get_doc_name(chunk)
    page_num = _get_page_number(chunk)
    header = f"[Document: {doc_name}, Page {page_num}]\nContent:\n"
    total_chars = len(header) + len(content) + 10  # separator overhead
    return max(1, int((total_chars / 3.0) * 1.1))


def analyze_document_coverage(
    candidates: List[Any],
    query: str = "",
    scores: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Analyze the document distribution of candidate chunks to determine
    whether the query requires multi-document evidence.

    Returns a dict with:
      - doc_distribution: {doc_name: [chunk_indices]}
      - relevant_docs: list of doc_names considered relevant
      - is_multi_document: bool
      - coverage_decision: str explanation
    """
    if not candidates:
        return {
            "doc_distribution": {},
            "relevant_docs": [],
            "is_multi_document": False,
            "coverage_decision": "No candidates available"
        }

    # Group candidates by document
    doc_groups: Dict[str, List[int]] = defaultdict(list)
    doc_scores: Dict[str, List[float]] = defaultdict(list)

    for idx, chunk in enumerate(candidates):
        doc_name = _get_doc_name(chunk)
        doc_groups[doc_name].append(idx)
        score = _get_score(chunk, scores)
        doc_scores[doc_name].append(score)

    # Calculate per-document relevance metrics
    doc_relevance: Dict[str, float] = {}
    for doc_name, score_list in doc_scores.items():
        # Use max score as primary signal, count as secondary
        max_score = max(score_list) if score_list else 0.0
        count_factor = min(1.0, len(score_list) / 3.0)  # normalize by 3 chunks
        doc_relevance[doc_name] = max_score * 0.7 + count_factor * 0.3 * max_score

    if not doc_relevance:
        return {
            "doc_distribution": dict(doc_groups),
            "relevant_docs": [],
            "is_multi_document": False,
            "coverage_decision": "No scored documents"
        }

    # Determine relevance threshold
    top_score = max(doc_relevance.values())
    # A document is considered relevant if its relevance is at least 30% of the top document
    relevance_threshold = top_score * 0.30

    relevant_docs = [
        doc_name for doc_name, rel in sorted(doc_relevance.items(), key=lambda x: x[1], reverse=True)
        if rel >= relevance_threshold
    ]

    # Check query for explicit multi-document signals
    q_lower = query.lower()
    multi_doc_signals = [
        r'\bcompare\b', r'\bcontrast\b', r'\bvs\.?\b', r'\bversus\b',
        r'\bdifference\s+between\b', r'\bboth\b', r'\beach\b',
        r'\bcross-document\b', r'\bmulti-document\b',
        r'\bconflict\b', r'\bdiscrepancy\b', r'\bcontradiction\b',
    ]
    has_explicit_multi_doc_signal = any(re.search(p, q_lower) for p in multi_doc_signals)

    is_multi_document = len(relevant_docs) > 1
    if has_explicit_multi_doc_signal and len(doc_groups) > 1:
        # Force multi-document if query explicitly requests comparison
        is_multi_document = True
        # Ensure at least the top 2 documents are considered relevant
        if len(relevant_docs) < 2:
            all_docs_sorted = sorted(doc_relevance.items(), key=lambda x: x[1], reverse=True)
            relevant_docs = [d[0] for d in all_docs_sorted[:max(2, len(relevant_docs))]]

    coverage_decision = (
        f"Multi-document: {len(relevant_docs)} relevant docs "
        f"(threshold={relevance_threshold:.4f}, top={top_score:.4f})"
        if is_multi_document
        else f"Single-document: only 1 document meets relevance threshold"
    )

    return {
        "doc_distribution": dict(doc_groups),
        "relevant_docs": relevant_docs,
        "is_multi_document": is_multi_document,
        "coverage_decision": coverage_decision,
        "doc_relevance": {k: round(v, 5) for k, v in doc_relevance.items()},
    }


def deduplicate_chunks(
    chunks: List[Any],
    similarity_threshold: float = 0.85,
) -> List[Any]:
    """
    Remove near-duplicate chunks while preserving order and provenance.
    Uses word-level comparison and exact normalized matching.
    """
    if len(chunks) <= 1:
        return chunks

    deduplicated: List[Any] = []
    seen_texts: List[str] = []

    for chunk in chunks:
        content = _get_content(chunk)
        if not content:
            deduplicated.append(chunk)
            continue

        is_duplicate = False
        for seen in seen_texts:
            if _are_near_duplicates(content, seen, similarity_threshold):
                is_duplicate = True
                break

        if not is_duplicate:
            seen_texts.append(content)
            deduplicated.append(chunk)

    return deduplicated


def balanced_evidence_allocation(
    candidates: List[Any],
    budget: int = 8,
    max_tokens: int = 3200,
    query: str = "",
    scores: Optional[Dict[str, float]] = None,
) -> Tuple[List[Any], Dict[str, Any]]:
    """
    Select evidence chunks with balanced multi-document coverage.

    Algorithm:
      1. Analyze document coverage to identify relevant documents
      2. For single-document queries, use standard top-K (no change)
      3. For multi-document queries, allocate slots proportionally
      4. Within each document, select by RRF/relevance score
      5. Deduplicate near-identical chunks
      6. Enforce token budget

    Returns:
      (selected_chunks, allocation_metadata)

    allocation_metadata includes:
      - candidate_document_distribution
      - selected_document_distribution
      - evidence_allocation
      - selected_pages
      - diversity_decision
    """
    if not candidates:
        return [], {
            "candidate_document_distribution": {},
            "selected_document_distribution": {},
            "evidence_allocation": {},
            "selected_pages": [],
            "diversity_decision": "no_candidates",
        }

    # Step 1: Analyze coverage
    coverage = analyze_document_coverage(candidates, query, scores)
    relevant_docs = coverage["relevant_docs"]
    is_multi_document = coverage["is_multi_document"]

    # Step 2: Single-document fast path
    if not is_multi_document or len(relevant_docs) <= 1:
        # Standard top-K by score, preserving existing behavior
        eligible = (
            [c for c in candidates if _get_doc_name(c) in relevant_docs]
            if relevant_docs
            else candidates
        )
        scored_candidates = sorted(
            eligible,
            key=lambda c: _get_score(c, scores),
            reverse=True
        )
        deduped = deduplicate_chunks(scored_candidates)
        selected = _apply_token_budget(deduped[:budget], max_tokens)

        return selected, _build_allocation_metadata(
            candidates, selected, coverage, "single_document_topk"
        )

    # Step 3: Multi-document balanced allocation
    # Group candidates by document
    doc_chunks: Dict[str, List[Any]] = defaultdict(list)
    for chunk in candidates:
        doc_name = _get_doc_name(chunk)
        doc_chunks[doc_name].append(chunk)

    # Sort chunks within each document by score (descending)
    for doc_name in doc_chunks:
        doc_chunks[doc_name].sort(
            key=lambda c: _get_score(c, scores),
            reverse=True
        )

    # Step 4: Compute slot allocation
    num_relevant = len(relevant_docs)
    base_slots = budget // num_relevant
    extra_slots = budget % num_relevant

    # Allocate slots: distribute remainder to docs with highest relevance scores
    doc_slots: Dict[str, int] = {}
    for i, doc_name in enumerate(relevant_docs):
        doc_slots[doc_name] = base_slots + (1 if i < extra_slots else 0)

    # Step 5: Select top chunks from each document
    selected: List[Any] = []
    for doc_name in relevant_docs:
        available = doc_chunks.get(doc_name, [])
        slots = doc_slots.get(doc_name, 0)
        # Deduplicate within each document first
        deduped_doc = deduplicate_chunks(available)
        selected.extend(deduped_doc[:slots])

    # Step 6: Global deduplication across documents
    selected = deduplicate_chunks(selected)

    # Step 7: If we have remaining budget after dedup, fill from best remaining
    if len(selected) < budget:
        selected_set = set(id(c) for c in selected)
        remaining = [
            c for c in candidates
            if id(c) not in selected_set and _get_doc_name(c) in relevant_docs
        ]
        remaining.sort(key=lambda c: _get_score(c, scores), reverse=True)
        remaining_deduped = deduplicate_chunks(remaining)
        for chunk in remaining_deduped:
            if len(selected) >= budget:
                break
            # Verify it's not a duplicate of already selected
            chunk_content = _get_content(chunk)
            is_dup = any(
                _are_near_duplicates(chunk_content, _get_content(sel), similarity_threshold=0.85)
                for sel in selected
            )
            if not is_dup:
                selected.append(chunk)

    # Step 8: Sort selected by document and page for consistent ordering
    selected.sort(key=lambda c: (_get_doc_name(c), _get_page_number(c)))

    # Step 9: Apply token budget
    selected = _apply_token_budget(selected, max_tokens)

    return selected, _build_allocation_metadata(
        candidates, selected, coverage, "balanced_multi_document"
    )


def _apply_token_budget(chunks: List[Any], max_tokens: int) -> List[Any]:
    """Enforce token budget, dropping lowest-priority chunks last."""
    if not chunks:
        return chunks

    current_tokens = 0
    budgeted: List[Any] = []

    for chunk in chunks:
        t = _estimate_chunk_tokens(chunk)
        if current_tokens + t <= max_tokens or not budgeted:
            budgeted.append(chunk)
            current_tokens += t
        else:
            break  # Budget exhausted

    return budgeted


def _build_allocation_metadata(
    candidates: List[Any],
    selected: List[Any],
    coverage: Dict[str, Any],
    strategy: str,
) -> Dict[str, Any]:
    """Build the allocation metadata for audit trace."""
    # Candidate distribution
    cand_dist: Dict[str, int] = defaultdict(int)
    for c in candidates:
        cand_dist[_get_doc_name(c)] += 1

    # Selected distribution
    sel_dist: Dict[str, int] = defaultdict(int)
    sel_pages: Dict[str, List[int]] = defaultdict(list)
    for c in selected:
        doc_name = _get_doc_name(c)
        sel_dist[doc_name] += 1
        page = _get_page_number(c)
        if page and page not in sel_pages[doc_name]:
            sel_pages[doc_name].append(page)

    # Evidence allocation
    allocation = {}
    for doc_name in set(list(cand_dist.keys()) + list(sel_dist.keys())):
        allocation[doc_name] = {
            "candidates": cand_dist.get(doc_name, 0),
            "selected": sel_dist.get(doc_name, 0),
            "pages": sorted(sel_pages.get(doc_name, [])),
        }

    # Flatten selected pages for summary
    all_selected_pages = []
    for doc_name, pages in sel_pages.items():
        for p in sorted(pages):
            all_selected_pages.append({"document": doc_name, "page": p})

    return {
        "candidate_document_distribution": dict(cand_dist),
        "selected_document_distribution": dict(sel_dist),
        "evidence_allocation": allocation,
        "selected_pages": all_selected_pages,
        "diversity_decision": strategy,
        "relevant_docs": coverage.get("relevant_docs", []),
        "is_multi_document": coverage.get("is_multi_document", False),
        "coverage_decision": coverage.get("coverage_decision", ""),
    }
