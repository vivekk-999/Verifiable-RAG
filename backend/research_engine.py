"""
Research-Grade Page-Aware Verifiable RAG Engine
================================================
System: "Page-Aware Verifiable RAG with Retrieval & Evidence Tracing and Cross-Document Conflict Detection"

Provides:
1. Page-Aware Evidence Model (exact source passages, page numbers, chapter/section metadata)
2. Observable Retrieval & Evidence Tracing (BM25, Dense, RRF fusion, route selection, context audit)
3. Claim-Level Citation Verification (grounding check, exact passage preservation, unsupported claim detection)
4. Cross-Document Conflict Detection (multi-dimensional claim comparison: subject, predicate, value, units, date/version, population, jurisdiction, conditions)
5. Auditable Answer Generation (structured grounded answers with verifiable provenance)
6. Ablation Experimentation Switches
"""

import os
import re
import time
import uuid
import json
import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, Union
from pydantic import BaseModel, Field

from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever
from rapidfuzz import fuzz

try:
    from .database import db_instance, get_db
    from .rag_engine import (
        rag_engine,
        QueryIntent,
        parse_query_intent,
        estimate_tokens,
        truncate_context_to_budget,
        format_page_ranges,
        MAX_RETRIEVED_CONTEXT_TOKENS,
        GEMINI_SAFE_INPUT_BUDGET
    )
    from .evidence_selector import balanced_evidence_allocation, analyze_document_coverage
except ImportError:
    from database import db_instance, get_db
    from rag_engine import (
        rag_engine,
        QueryIntent,
        parse_query_intent,
        estimate_tokens,
        truncate_context_to_budget,
        format_page_ranges,
        MAX_RETRIEVED_CONTEXT_TOKENS,
        GEMINI_SAFE_INPUT_BUDGET
    )
    from evidence_selector import balanced_evidence_allocation, analyze_document_coverage
from langchain_core.messages import SystemMessage, HumanMessage


# ─────────────────────────────────────────────────────────────────────────────
# 1. DATA MODELS & SCHEMAS
# ─────────────────────────────────────────────────────────────────────────────

class AblationConfig(BaseModel):
    """Configuration switches for reproducible ablation experiments."""
    page_aware_retrieval: bool = Field(default=True, description="Enable page boundary preservation and Page Store lookup")
    toc_routing: bool = Field(default=True, description="Enable TOC and Chapter structural routing")
    hybrid_retrieval: bool = Field(default=True, description="Enable BM25 + Dense RRF hybrid retrieval (if False, uses dense-only)")
    citation_verification: bool = Field(default=True, description="Enable claim-level citation verification & unsupported claim detection")
    conflict_detection: bool = Field(default=True, description="Enable multi-dimensional cross-document conflict detection")
    evidence_tracing: bool = Field(default=True, description="Capture and return detailed observable retrieval traces")


class EvidenceChunk(BaseModel):
    """Strict page-aware evidence chunk with verified provenance."""
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    source_text: str
    retrieval_method: str = "rrf_hybrid"
    retrieval_score: float = 0.0
    section: Optional[str] = None
    chapter: Optional[str] = None
    token_count: Optional[int] = None


class ClaimCitation(BaseModel):
    """Claim-level verification with exact supporting passage."""
    claim_id: str
    claim_text: str
    status: str = Field(..., description="'SUPPORTED' or 'UNSUPPORTED'")
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    page_number: Optional[int] = None
    chunk_id: Optional[str] = None
    exact_supporting_passage: Optional[str] = None
    confidence_score: float = 0.0
    unsupported_reason: Optional[str] = None


class NormalizedClaim(BaseModel):
    """Structured claim representation for multi-dimensional cross-document comparison."""
    claim_id: str
    document_id: str
    document_name: str
    page_number: int
    subject: str
    predicate: str
    value: str
    units: Optional[str] = None
    date_version: Optional[str] = None
    population: Optional[str] = None
    jurisdiction: Optional[str] = None
    conditions: Optional[str] = None
    raw_text: str


class ConflictComparison(BaseModel):
    """Evaluation of potential conflict between two normalized claims across documents."""
    claim_a: NormalizedClaim
    claim_b: NormalizedClaim
    status: str = Field(..., description="'SUPPORTED' | 'POSSIBLE_CONFLICT' | 'CONFIRMED_CONFLICT' | 'NOT_COMPARABLE'")
    differing_dimensions: List[str] = Field(default_factory=list)
    explanation: str
    comparability_rationale: Optional[str] = None


class ConflictDetectionResult(BaseModel):
    """Aggregated conflict detection analysis."""
    has_conflicts: bool = False
    total_comparisons: int = 0
    confirmed_conflicts: List[ConflictComparison] = Field(default_factory=list)
    possible_conflicts: List[ConflictComparison] = Field(default_factory=list)
    supported_pairs: List[ConflictComparison] = Field(default_factory=list)
    not_comparable_pairs: List[ConflictComparison] = Field(default_factory=list)
    summary_warning: Optional[str] = None


class RetrievalTrace(BaseModel):
    """Observable trace of retrieval and evidence scoring (no private CoT)."""
    trace_id: str
    query: str
    timestamp: str
    detected_intent: str
    selected_retrieval_route: str
    documents_searched: List[str]
    toc_chapter_route: Optional[Dict[str, Any]] = None
    bm25_candidates: List[Dict[str, Any]] = Field(default_factory=list)
    dense_candidates: List[Dict[str, Any]] = Field(default_factory=list)
    rrf_fusion: List[Dict[str, Any]] = Field(default_factory=list)
    selected_evidence: List[EvidenceChunk] = Field(default_factory=list)
    evidence_scores: Dict[str, float] = Field(default_factory=dict)
    evidence_allocation: Dict[str, Any] = Field(default_factory=dict, description="Balanced multi-document evidence allocation metadata")
    final_context: str = ""
    citation_assignment: List[Dict[str, Any]] = Field(default_factory=list)
    verification_result: Dict[str, Any] = Field(default_factory=dict)
    ablation_config: Dict[str, bool] = Field(default_factory=dict)


class AuditableAnswer(BaseModel):
    """Complete auditable research answer bundle."""
    query: str
    concise_grounded_answer: str
    claims: List[ClaimCitation]
    evidence: List[EvidenceChunk]
    trace: RetrievalTrace
    conflicts: ConflictDetectionResult
    ablation_config: AblationConfig
    audit_id: str
    created_at: str
    evidence_status: str = Field(default="SUPPORTED")


# API Request/Response Models
class ResearchQueryRequest(BaseModel):
    query: str
    document_ids: Optional[List[str]] = None
    document_names: Optional[List[str]] = None
    conversation_id: Optional[str] = None
    ablation_config: Optional[AblationConfig] = None
    response_mode: Optional[str] = "balanced"


class EvidenceRetrieveRequest(BaseModel):
    query: str
    document_ids: Optional[List[str]] = None
    document_names: Optional[List[str]] = None
    top_k: Optional[int] = 8
    ablation_config: Optional[AblationConfig] = None


class VerifyCitationsRequest(BaseModel):
    answer: str
    evidence_chunks: List[EvidenceChunk]
    confidence_threshold: Optional[float] = 0.45


class DetectConflictsRequest(BaseModel):
    evidence_chunks: Optional[List[EvidenceChunk]] = None
    document_ids: Optional[List[str]] = None
    document_names: Optional[List[str]] = None
    query: Optional[str] = None


class AuditExportRequest(BaseModel):
    audit_id: str
    format: Optional[str] = "json"  # json or markdown


# ─────────────────────────────────────────────────────────────────────────────
# 2. RESEARCH RAG ENGINE IMPLEMENTATION
# ─────────────────────────────────────────────────────────────────────────────

INSUFFICIENT_EVIDENCE_PATTERNS = [
    re.compile(r"^(i\s+(?:couldn['’]t|cannot|could\s+not|can\s+not)\s+find)", re.IGNORECASE),
    re.compile(r"^(no\s+(?:relevant\s+)?discussion|there\s+is\s+no\s+mention|sufficient\s+evidence\s+was\s+not\s+found)", re.IGNORECASE),
    re.compile(r"^(the\s+retrieved\s+document(?:s)?\s+(?:do\s+not|does\s+not|doesn['’]t|don['’]t)\s+contain)", re.IGNORECASE),
    re.compile(r"^(no\s+(?:direct\s+)?information\s+(?:is\s+available|was\s+found))", re.IGNORECASE),
    re.compile(r"^(based\s+on\s+the\s+retrieved\s+(?:context|document(?:s)?),\s+there\s+is\s+no)", re.IGNORECASE),
    re.compile(r"^(neither\s+document\s+mentions|the\s+provided\s+context\s+does\s+not\s+contain)", re.IGNORECASE),
    re.compile(r"^(i\s+was\s+unable\s+to\s+find|no\s+evidence\s+was\s+found)", re.IGNORECASE)
]

DISTINGUISHING_MODIFIERS = {
    'forward', 'reverse', 'training', 'inference', 'minimum', 'maximum',
    'input', 'output', 'encoder', 'decoder', 'client', 'server',
    'upstream', 'downstream', 'local', 'global', 'dense', 'sparse',
    'fast', 'slow', 'internal', 'external', 'primary', 'secondary'
}

NON_ENTITY_SUBJECTS = {
    'this', 'that', 'these', 'those', 'it', 'they', 'there', 'here',
    'what', 'which', 'who', 'whom', 'whose', 'why', 'how', 'when', 'where',
    'anything', 'something', 'everything', 'nothing', 'someone', 'anyone', 'everyone',
    'one', 'all', 'none', 'some', 'we', 'you', 'i', 'he', 'she',
    'the document', 'the author', 'the authors', 'the following', 'the figure',
    'the table', 'the result', 'the results'
}


class ResearchRAGEngine:
    """Verifiable RAG Engine with Retrieval/Evidence Tracing and Conflict Detection."""

    def __init__(self):
        self.audit_cache: Dict[str, AuditableAnswer] = {}

    def _split_into_claims(self, text: str) -> List[str]:
        """Split generated answer into atomic claim sentences, excluding absence meta-statements."""
        clean = re.sub(r'\[Document:\s*[^,\]]+(?:,\s*Page\s*[0-9]+)?\]', '', text)
        clean = re.sub(r'\[📄\s*[^\]]+\]\([^\)]+\)', '', clean)
        # Split on sentence terminals
        raw_sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9\(\"\'•\-])', clean)
        claims = []
        for s in raw_sentences:
            s_clean = s.strip()
            # Filter out pure markdown formatting, headers, or trivial fragments
            if len(s_clean) >= 15 and not s_clean.startswith("#") and not s_clean.startswith("|"):
                # Exclude sentences that express absence of evidence rather than verifiable factual claims
                if any(pat.search(s_clean) for pat in INSUFFICIENT_EVIDENCE_PATTERNS):
                    continue
                claims.append(s_clean)
        return claims

    def is_insufficient_evidence_response(self, text: str) -> bool:
        """Detect whether the answer is an insufficient evidence response."""
        text_clean = text.strip()
        if not text_clean:
            return True
        for pat in INSUFFICIENT_EVIDENCE_PATTERNS:
            if pat.search(text_clean):
                return True
        # If all extracted sentences were filtered as insufficient-evidence statements
        atomic_claims = self._split_into_claims(text_clean)
        if len(atomic_claims) == 0:
            return True
        return False

    def normalize_absence_assertions(self, text: str) -> str:
        """
        Conservative absence normalization: avoid declaring exhaustive document-wide absence based on top-k retrieval.
        Rewrites overconfident assertions like '[Doc] does not describe X at all'
        into 'No relevant discussion of X was found in the retrieved evidence.'
        """
        p1 = re.compile(r'((?:The\s+document|[A-Za-z0-9_\-\.\s]+\.pdf)\s+does\s+not\s+(?:describe|mention|contain|discuss)\s+(.*?)\s+at\s+all\.?)', re.IGNORECASE)
        text = p1.sub(r'No relevant discussion of \2 was found in the retrieved evidence.', text)

        p2 = re.compile(r'((?:The\s+document|[A-Za-z0-9_\-\.\s]+\.pdf)\s+does\s+not\s+contain\s+(?:any\s+)?information\s+(?:about|on)\s+([^.]+)\.?)', re.IGNORECASE)
        text = p2.sub(r'No relevant discussion of \2 was found in the retrieved evidence.', text)

        p3 = re.compile(r'(There\s+is\s+no\s+mention\s+of\s+(.*?)\s+(?:anywhere\s+in\s+the\s+document|in\s+the\s+document\s+at\s+all)\.?)', re.IGNORECASE)
        text = p3.sub(r'No relevant discussion of \2 was found in the retrieved evidence.', text)
        return text


    def _extract_best_passage(self, claim: str, source_text: str) -> Tuple[Optional[str], float]:
        """Find the exact passage within source_text that best supports the claim."""
        if not source_text or not claim:
            return None, 0.0

        # Break source text into sliding windows / sentences
        source_sentences = re.split(r'(?<=[.!?\n])\s+', source_text)
        best_score = 0.0
        best_passage = None

        claim_lower = claim.lower()
        claim_words = set(re.findall(r'\b\w{3,}\b', claim_lower))

        # Check single sentences and pairs of adjacent sentences
        candidate_blocks = []
        for i, s in enumerate(source_sentences):
            s_stripped = s.strip()
            if len(s_stripped) > 10:
                candidate_blocks.append(s_stripped)
            if i + 1 < len(source_sentences):
                pair = f"{s_stripped} {source_sentences[i+1].strip()}"
                if len(pair) > 20:
                    candidate_blocks.append(pair)

        if not candidate_blocks:
            candidate_blocks = [source_text]

        for block in candidate_blocks:
            block_lower = block.lower()
            block_words = set(re.findall(r'\b\w{3,}\b', block_lower))
            
            # Word overlap ratio
            if not claim_words:
                overlap = 0.0
            else:
                overlap = len(claim_words.intersection(block_words)) / len(claim_words)
            
            # Fuzzy match ratio
            token_set = fuzz.token_set_ratio(claim_lower, block_lower) / 100.0
            partial = fuzz.partial_ratio(claim_lower, block_lower) / 100.0

            # Composite confidence score
            composite = (overlap * 0.45) + (token_set * 0.40) + (partial * 0.15)
            if composite > best_score:
                best_score = composite
                best_passage = block

        return best_passage, best_score

    async def retrieve_evidence_with_trace(
        self,
        query: str,
        doc_names: Optional[List[str]] = None,
        top_k: int = 8,
        ablation: Optional[AblationConfig] = None,
        chat_history: Optional[List[Any]] = None
    ) -> Tuple[List[EvidenceChunk], RetrievalTrace]:
        """Execute page-aware retrieval with full observable trace and ablation support."""
        await rag_engine.ensure_initialized()
        ablation = ablation or AblationConfig()
        trace_id = f"trace_{uuid.uuid4().hex[:12]}"
        db = await get_db()

        # Step 1: Document Scoping
        scoped_docs: List[Document] = []
        target_doc_ids = set()
        target_filenames = set()

        if doc_names:
            doc_query = {"$or": [
                {"document_id": {"$in": list(doc_names)}},
                {"filename": {"$in": list(doc_names)}},
                {"disk_filename": {"$in": list(doc_names)}}
            ]}
            matched_docs = await db["documents"].find(doc_query).to_list(length=None)
            for d in matched_docs:
                if d.get("document_id"):
                    target_doc_ids.add(d["document_id"])
                if d.get("filename"):
                    target_filenames.add(d["filename"])
            target_doc_ids.update(doc_names)
            target_filenames.update(doc_names)

            if rag_engine.all_docs:
                scoped_docs = [
                    d for d in rag_engine.all_docs
                    if (d.metadata.get("document_id") in target_doc_ids)
                    or (d.metadata.get("source") in target_filenames)
                    or (d.metadata.get("filename") in target_filenames)
                ]

            if not scoped_docs and target_doc_ids:
                chunks_from_db = await db["chunks"].find({
                    "$or": [
                        {"document_id": {"$in": list(target_doc_ids)}},
                        {"source": {"$in": list(target_filenames)}},
                        {"filename": {"$in": list(target_filenames)}},
                    ]
                }).to_list(length=None)
                if chunks_from_db:
                    scoped_docs = [
                        Document(page_content=c.get("content") or c.get("text", ""), metadata=c.get("metadata", {}))
                        for c in chunks_from_db
                    ]
        else:
            scoped_docs = rag_engine.all_docs

        documents_searched = sorted(list(target_filenames if target_filenames else set(d.metadata.get("source", "Unknown") for d in scoped_docs)))

        # Step 2: Intent & Route Resolution
        intent_mode, intent_meta = parse_query_intent(query, chat_history=chat_history)
        selected_route = "hybrid_rrf"
        toc_chapter_route = None

        evidence_chunks: List[EvidenceChunk] = []
        bm25_candidates: List[Dict[str, Any]] = []
        dense_candidates: List[Dict[str, Any]] = []
        rrf_fusion: List[Dict[str, Any]] = []
        evidence_scores: Dict[str, float] = {}
        allocation_metadata: Dict[str, Any] = {}

        # ── Route Selection with Ablation Switch ──
        if ablation.toc_routing and intent_mode == QueryIntent.MODE_CHAPTER:
            selected_route = "toc_chapter_route"
            ch_num = intent_meta.get("chapter_num", 1)
            toc_chapter_route = {"target_chapter": ch_num, "detected": True}
            
            # Find chapter pages from TOC
            doc_id = list(target_doc_ids)[0] if target_doc_ids else (scoped_docs[0].metadata.get("document_id") if scoped_docs else None)
            doc_meta = await db["documents"].find_one({"$or": [{"document_id": doc_id}, {"filename": doc_names[0] if doc_names else ""}]})
            toc = (doc_meta or {}).get("toc", [])
            target_ch = next((item for item in toc if item.get("chapter_number") == ch_num), None)

            if target_ch:
                toc_chapter_route["chapter_title"] = target_ch.get("title")
                toc_chapter_route["page_start"] = target_ch.get("page_start")
                toc_chapter_route["page_end"] = target_ch.get("page_end")
                p_start = target_ch.get("page_start", 1)
                p_end = min(target_ch.get("page_end", p_start), p_start + 4)
                
                # Fetch page chunks
                p_records = await db["pages"].find({
                    "$or": [{"document_id": doc_id, "page_number": {"$gte": p_start, "$lte": p_end}}]
                }).sort("page_number", 1).to_list(length=10)

                for rec in p_records:
                    p_num = rec.get("page_number", p_start)
                    txt = rec.get("text", "")
                    chunk_id = f"{doc_id}_toc_p{p_num}"
                    ev = EvidenceChunk(
                        chunk_id=chunk_id,
                        document_id=doc_id or "doc",
                        document_name=(doc_meta or {}).get("filename", "document.pdf"),
                        page_number=p_num,
                        source_text=txt,
                        retrieval_method="toc_chapter_route",
                        retrieval_score=1.0,
                        chapter=target_ch.get("title")
                    )
                    evidence_chunks.append(ev)
                    evidence_scores[chunk_id] = 1.0

        elif ablation.page_aware_retrieval and intent_mode == QueryIntent.MODE_PAGE:
            selected_route = "page_store_direct"
            target_p = intent_meta.get("target_page", 1)
            active_doc_id = list(target_doc_ids)[0] if target_doc_ids else (scoped_docs[0].metadata.get("document_id") if scoped_docs else None)
            active_filename = list(target_filenames)[0] if target_filenames else (scoped_docs[0].metadata.get("source") if scoped_docs else "Document")
            
            page_rec = await db["pages"].find_one({
                "$or": [
                    {"document_id": active_doc_id, "page_number": target_p},
                    {"filename": active_filename, "page_number": target_p}
                ]
            })
            if page_rec:
                p_text = page_rec.get("text", "")
                chunk_id = f"{active_doc_id}_p{target_p}"
                ev = EvidenceChunk(
                    chunk_id=chunk_id,
                    document_id=active_doc_id or "doc",
                    document_name=active_filename,
                    page_number=target_p,
                    source_text=p_text,
                    retrieval_method="page_store_direct",
                    retrieval_score=1.0
                )
                evidence_chunks.append(ev)
                evidence_scores[chunk_id] = 1.0

        # Step 3: BM25 + Dense Hybrid Retrieval (or Dense-Only baseline if hybrid_retrieval=False)
        if not evidence_chunks:
            # 1. BM25 Candidates
            scoped_bm25 = None
            if ablation.hybrid_retrieval and scoped_docs:
                try:
                    scoped_bm25 = BM25Retriever.from_documents(scoped_docs)
                    scoped_bm25.k = top_k * 2
                except Exception as bm_err:
                    print(f"[RESEARCH] BM25 creation error: {bm_err}")

            bm25_res = []
            if scoped_bm25 and ablation.hybrid_retrieval:
                try:
                    bm25_res = scoped_bm25.invoke(query)
                except Exception:
                    bm25_res = []

            for rank, doc in enumerate(bm25_res[:10], start=1):
                cid = doc.metadata.get("chunk_id") or f"bm25_{rank}"
                p_num = doc.metadata.get("page_number") or doc.metadata.get("page") or 1
                doc_name = doc.metadata.get("source") or doc.metadata.get("filename") or "Document"
                bm25_candidates.append({
                    "rank": rank,
                    "chunk_id": cid,
                    "document_name": doc_name,
                    "page_number": p_num,
                    "snippet": doc.page_content[:180].replace("\n", " "),
                    "score": round(1.0 / (60 + rank), 4)
                })

            # 2. Dense Vector Candidates
            vec_res = []
            sync_vector_collection = db_instance.get_sync_collection("vector_store")
            v_db = rag_engine._get_vector_store(sync_vector_collection)
            try:
                v_retriever = v_db.as_retriever(search_kwargs={"k": top_k * 2})
                vec_res = v_retriever.invoke(query)
            except Exception:
                vec_res = []

            # Local Dense Embedding Fallback (for local MongoDB without Atlas $vectorSearch)
            if not vec_res and scoped_docs and rag_engine.embeddings:
                try:
                    import numpy as np
                    q_emb = np.array(rag_engine.embeddings.embed_query(query))
                    q_norm = np.linalg.norm(q_emb) or 1.0
                    doc_candidates = scoped_docs[:120]
                    d_embs = np.array(rag_engine.embeddings.embed_documents([d.page_content for d in doc_candidates]))
                    d_norms = np.linalg.norm(d_embs, axis=1)
                    d_norms[d_norms == 0] = 1.0
                    cos_sims = np.dot(d_embs, q_emb) / (d_norms * q_norm)
                    sorted_indices = np.argsort(cos_sims)[::-1]
                    vec_res = [doc_candidates[idx] for idx in sorted_indices[:top_k * 2]]
                except Exception as emb_err:
                    print(f"[RESEARCH] Local dense fallback notice: {emb_err}")

            if doc_names:
                doc_identifiers_set = set(doc_names)
                vec_res = [
                    d for d in vec_res
                    if (d.metadata.get("document_id") in doc_identifiers_set)
                    or (d.metadata.get("source") in doc_identifiers_set)
                    or (d.metadata.get("filename") in doc_identifiers_set)
                ]

            for rank, doc in enumerate(vec_res[:10], start=1):
                cid = doc.metadata.get("chunk_id") or f"dense_{rank}"
                p_num = doc.metadata.get("page_number") or doc.metadata.get("page") or 1
                doc_name = doc.metadata.get("source") or doc.metadata.get("filename") or "Document"
                dense_candidates.append({
                    "rank": rank,
                    "chunk_id": cid,
                    "document_name": doc_name,
                    "page_number": p_num,
                    "snippet": doc.page_content[:180].replace("\n", " "),
                    "score": round(1.0 / (60 + rank), 4)
                })

            # 3. RRF Fusion (or Dense-Only if hybrid_retrieval=False)
            rrf_k = 60
            scores: Dict[str, float] = {}
            doc_map: Dict[str, Document] = {}

            if ablation.hybrid_retrieval:
                selected_route = "hybrid_rrf"
                for rank, doc in enumerate(bm25_res):
                    key = doc.metadata.get("chunk_id") or f"{doc.metadata.get('source')}_{doc.metadata.get('page_number')}_{doc.page_content[:60]}"
                    scores[key] = scores.get(key, 0.0) + (1.0 / (rrf_k + rank + 1))
                    doc_map[key] = doc
                for rank, doc in enumerate(vec_res):
                    key = doc.metadata.get("chunk_id") or f"{doc.metadata.get('source')}_{doc.metadata.get('page_number')}_{doc.page_content[:60]}"
                    scores[key] = scores.get(key, 0.0) + (1.0 / (rrf_k + rank + 1))
                    doc_map[key] = doc
            else:
                selected_route = "dense_baseline"
                for rank, doc in enumerate(vec_res):
                    key = doc.metadata.get("chunk_id") or f"{doc.metadata.get('source')}_{doc.metadata.get('page_number')}_{doc.page_content[:60]}"
                    scores[key] = 1.0 / (rrf_k + rank + 1)
                    doc_map[key] = doc

            ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)

            # Build full candidate pool as EvidenceChunks for balanced selection
            candidate_pool: List[EvidenceChunk] = []
            candidate_scores: Dict[str, float] = {}
            for rank, (k, s) in enumerate(ranked, start=1):
                d = doc_map[k]
                p_num = d.metadata.get("page_number") or d.metadata.get("page") or 1
                doc_name = d.metadata.get("source") or d.metadata.get("filename") or "Document"
                cid = d.metadata.get("chunk_id") or k
                rrf_fusion.append({
                    "rank": rank,
                    "chunk_id": cid,
                    "document_name": doc_name,
                    "page_number": p_num,
                    "rrf_score": round(s, 5)
                })
                ev = EvidenceChunk(
                    chunk_id=cid,
                    document_id=d.metadata.get("document_id") or "doc",
                    document_name=doc_name,
                    page_number=p_num,
                    source_text=d.page_content,
                    retrieval_method=selected_route,
                    retrieval_score=round(s, 5),
                    chapter=d.metadata.get("chapter"),
                    section=d.metadata.get("section")
                )
                candidate_pool.append(ev)
                candidate_scores[cid] = round(s, 5)

            # ── BALANCED MULTI-DOCUMENT EVIDENCE SELECTION ──
            # Replaces naive global top-K with document-coverage-aware allocation
            selected_evidence, allocation_metadata = balanced_evidence_allocation(
                candidates=candidate_pool,
                budget=top_k,
                max_tokens=MAX_RETRIEVED_CONTEXT_TOKENS,
                query=query,
                scores=candidate_scores,
            )
            evidence_chunks = selected_evidence
            for ev in evidence_chunks:
                evidence_scores[ev.chunk_id] = ev.retrieval_score

            print(f"[RESEARCH] Evidence allocation: {allocation_metadata.get('diversity_decision', 'unknown')} | "
                  f"Candidates: {len(candidate_pool)} | Selected: {len(evidence_chunks)} | "
                  f"Docs: {allocation_metadata.get('selected_document_distribution', {})}")

        # Truncate context to safe budget
        fmt_ctx_blocks = []
        for ev in evidence_chunks:
            fmt_ctx_blocks.append(f"[Document: {ev.document_name}, Page {ev.page_number}]\nContent:\n{ev.source_text}")
        final_context = "\n\n---\n\n".join(fmt_ctx_blocks)

        trace = RetrievalTrace(
            trace_id=trace_id,
            query=query,
            timestamp=datetime.now().isoformat(),
            detected_intent=intent_mode,
            selected_retrieval_route=selected_route,
            documents_searched=documents_searched,
            toc_chapter_route=toc_chapter_route,
            bm25_candidates=bm25_candidates if ablation.evidence_tracing else [],
            dense_candidates=dense_candidates if ablation.evidence_tracing else [],
            rrf_fusion=rrf_fusion if ablation.evidence_tracing else [],
            selected_evidence=evidence_chunks,
            evidence_scores=evidence_scores,
            evidence_allocation=allocation_metadata if ablation.evidence_tracing else {},
            final_context=final_context,
            ablation_config=ablation.model_dump()
        )

        return evidence_chunks, trace

    def verify_citations_and_claims(
        self,
        answer: str,
        evidence_chunks: List[EvidenceChunk],
        ablation: Optional[AblationConfig] = None,
        confidence_threshold: float = 0.40
    ) -> Tuple[List[ClaimCitation], Dict[str, Any]]:
        """Perform claim-level citation verification against exact evidence passages."""
        ablation = ablation or AblationConfig()
        claims_text = self._split_into_claims(answer)
        citations: List[ClaimCitation] = []
        verified_count = 0
        unsupported_count = 0

        for idx, claim_str in enumerate(claims_text, start=1):
            claim_id = f"claim_{idx}"
            
            if not ablation.citation_verification:
                # Ablated mode: Raw citation without verification check
                top_ev = evidence_chunks[0] if evidence_chunks else None
                citations.append(ClaimCitation(
                    claim_id=claim_id,
                    claim_text=claim_str,
                    status="SUPPORTED" if top_ev else "UNSUPPORTED",
                    document_id=top_ev.document_id if top_ev else None,
                    document_name=top_ev.document_name if top_ev else None,
                    page_number=top_ev.page_number if top_ev else None,
                    chunk_id=top_ev.chunk_id if top_ev else None,
                    exact_supporting_passage=top_ev.source_text[:200] if top_ev else None,
                    confidence_score=0.5
                ))
                continue

            best_chunk: Optional[EvidenceChunk] = None
            best_passage: Optional[str] = None
            highest_score: float = 0.0

            for ev in evidence_chunks:
                passage, score = self._extract_best_passage(claim_str, ev.source_text)
                if score > highest_score:
                    highest_score = score
                    best_passage = passage
                    best_chunk = ev

            if highest_score >= confidence_threshold and best_chunk is not None:
                citations.append(ClaimCitation(
                    claim_id=claim_id,
                    claim_text=claim_str,
                    status="SUPPORTED",
                    document_id=best_chunk.document_id,
                    document_name=best_chunk.document_name,
                    page_number=best_chunk.page_number,
                    chunk_id=best_chunk.chunk_id,
                    exact_supporting_passage=best_passage,
                    confidence_score=round(highest_score, 3)
                ))
                verified_count += 1
            else:
                citations.append(ClaimCitation(
                    claim_id=claim_id,
                    claim_text=claim_str,
                    status="UNSUPPORTED",
                    document_id=None,
                    document_name=None,
                    page_number=None,
                    chunk_id=None,
                    exact_supporting_passage=None,
                    confidence_score=round(highest_score, 3),
                    unsupported_reason="No retrieved chunk provides verified factual evidence for this assertion."
                ))
                unsupported_count += 1

        summary = {
            "total_claims": len(claims_text),
            "verified_claims": verified_count,
            "unsupported_claims": unsupported_count,
            "faithfulness_score": round(verified_count / len(claims_text), 3) if claims_text else 1.0
        }
        return citations, summary

    def _extract_normalized_claims(self, evidence_chunks: List[EvidenceChunk]) -> List[NormalizedClaim]:
        """Extract multi-dimensional normalized claims from retrieved evidence chunks with strict entity validation."""
        claims: List[NormalizedClaim] = []
        
        # Regex patterns for dimensions
        date_pattern = re.compile(r'\b(19\d\d|20\d\d|v\d+(?:\.\d+)?|version\s*\d+(?:\.\d+)?|dated\s+\w+\s+\d{4})\b', re.IGNORECASE)
        unit_pattern = re.compile(r'\b(ms|milliseconds|seconds|s|minutes|min|hours|hrs|gb|mb|tb|kb|%|percent|bps|mbps|req/sec|qps|nodes|replicas|pages)\b', re.IGNORECASE)
        jurisdiction_pattern = re.compile(r'\b(US|USA|United States|EU|European Union|UK|California|GDPR|HIPAA|FERPA|Federal|State)\b', re.IGNORECASE)
        population_pattern = re.compile(r'\b(adults|children|patients|users|clients|enterprise|benchmark|distributed|in-memory|cloud)\b', re.IGNORECASE)
        condition_pattern = re.compile(r'\b(under\s+load|at\s+rest|in\s+parallel|when\s+cached|during\s+failover|with\s+\w+|without\s+\w+|default\s+mode)\b', re.IGNORECASE)

        for ev in evidence_chunks:
            sentences = re.split(r'(?<=[.!?])\s+', ev.source_text)
            for s_idx, sent in enumerate(sentences):
                sent_clean = sent.strip()
                if len(sent_clean) < 15 or len(sent_clean) > 300:
                    continue

                # 1. Filter out interrogative sentences (questions are inquiries, not factual claims)
                if sent_clean.endswith('?') or re.match(r'^(what|why|how|when|where|who|whom|which|does|do|is|are|can|could|would|should)\b', sent_clean, re.IGNORECASE):
                    continue

                # 2. Filter out document headings, section titles, or bullet points without full predicates
                if sent_clean.startswith('#') or re.match(r'^(Topic\s+\d+|Chapter\s+\d+|Section\s+\d+|Part\s+\d+|Table\s+\d+|Figure\s+\d+)\b', sent_clean, re.IGNORECASE):
                    continue

                # 3. Identify subject, predicate, and value candidates
                # Look for common relational patterns: "<Subject> achieves/has/requires/is <Value>"
                match = re.search(r'([A-Z][\w\s\-]{2,40})\s+(is|are|achieves|provides|requires|supports|spans|stores|contains|limits|delivers)\s+([^.,;\n]+)', sent_clean)
                if match:
                    raw_subj = match.group(1).strip()
                    pred = match.group(2).strip().lower()
                    raw_val = match.group(3).strip()

                    # Clean and validate subject
                    subj = re.sub(r'^[^\w]+|[^\w]+$', '', raw_subj).strip()
                    if '?' in subj or len(subj) < 3:
                        continue

                    # Reject relative clause boundaries (e.g. "The model only knows what")
                    if re.search(r'\b(knows|thinks|believes|says|means|shows|indicates)\s+what\b', subj, re.IGNORECASE):
                        continue

                    # Reject non-entity pronoun subjects
                    core_subj = re.sub(r'^(a|an|the|this|that|these|those)\s+', '', subj, flags=re.IGNORECASE).strip()
                    core_lower = core_subj.lower()
                    if (
                        core_lower in NON_ENTITY_SUBJECTS 
                        or any(core_lower.startswith(p) for p in ("everything", "anything", "something", "nothing", "everyone", "anyone", "someone", "no one"))
                        or len(core_subj) < 3
                    ):
                        continue

                    # Clean value
                    val = re.sub(r'[?:]+$', '', raw_val).strip()
                    if len(val) < 3:
                        continue

                    date_m = date_pattern.search(sent_clean)
                    unit_m = unit_pattern.search(sent_clean)
                    jur_m = jurisdiction_pattern.search(sent_clean)
                    pop_m = population_pattern.search(sent_clean)
                    cond_m = condition_pattern.search(sent_clean)

                    claims.append(NormalizedClaim(
                        claim_id=f"{ev.chunk_id}_claim_{s_idx}",
                        document_id=ev.document_id,
                        document_name=ev.document_name,
                        page_number=ev.page_number,
                        subject=subj,
                        predicate=pred,
                        value=val,
                        units=unit_m.group(0).lower() if unit_m else None,
                        date_version=date_m.group(0) if date_m else None,
                        population=pop_m.group(0) if pop_m else None,
                        jurisdiction=jur_m.group(0) if jur_m else None,
                        conditions=cond_m.group(0) if cond_m else None,
                        raw_text=sent_clean
                    ))

        return claims

    def assess_claim_comparability(
        self,
        c1: NormalizedClaim,
        c2: NormalizedClaim
    ) -> Tuple[bool, str, List[str]]:
        """
        Evaluates whether two claims are truly comparable for conflict detection.
        Returns: (is_comparable, rationale, differing_dimensions)
        """
        differing_dims = []
        if c1.date_version and c2.date_version and c1.date_version.lower() != c2.date_version.lower():
            differing_dims.append("date/version")
        if c1.population and c2.population and c1.population.lower() != c2.population.lower():
            differing_dims.append("population")
        if c1.jurisdiction and c2.jurisdiction and c1.jurisdiction.lower() != c2.jurisdiction.lower():
            differing_dims.append("jurisdiction")
        if c1.conditions and c2.conditions and c1.conditions.lower() != c2.conditions.lower():
            differing_dims.append("conditions")
        if c1.units and c2.units and c1.units.lower() != c2.units.lower():
            differing_dims.append("units")

        if differing_dims:
            return (
                False,
                f"Statements evaluate distinct contextual dimensions ({c1.date_version or c1.conditions or c1.population} vs {c2.date_version or c2.conditions or c2.population}).",
                differing_dims
            )

        s1 = c1.subject.strip().lower()
        s2 = c2.subject.strip().lower()

        # Check distinguishing concept qualifiers (e.g. forward vs reverse, training vs inference)
        words1 = set(re.findall(r'\b\w+\b', s1))
        words2 = set(re.findall(r'\b\w+\b', s2))
        diff_mods = (words1 & DISTINGUISHING_MODIFIERS) ^ (words2 & DISTINGUISHING_MODIFIERS)
        if diff_mods:
            return (
                False,
                f"Subjects reference distinct concepts due to differing qualifiers ({', '.join(diff_mods)}).",
                ["concept_modifier"]
            )

        # Subject equivalence
        subj_sort_sim = fuzz.token_sort_ratio(s1, s2)
        if subj_sort_sim < 75:
            return (
                False,
                f"Subjects '{c1.subject}' and '{c2.subject}' refer to distinct entities or topics (similarity {subj_sort_sim}% < 75%).",
                ["subject"]
            )

        # Predicate alignment
        pred1 = c1.predicate.strip().lower()
        pred2 = c2.predicate.strip().lower()
        pred_sim = fuzz.ratio(pred1, pred2)
        if pred_sim < 70 and pred1 != pred2:
            return (
                False,
                f"Predicates '{c1.predicate}' and '{c2.predicate}' evaluate different properties or relations.",
                ["predicate"]
            )

        return True, "Claims evaluate comparable entities and properties under aligned conditions.", []

    def detect_cross_document_conflicts(
        self,
        evidence_chunks: List[EvidenceChunk],
        ablation: Optional[AblationConfig] = None
    ) -> ConflictDetectionResult:
        """Lightweight multi-dimensional claim comparison pipeline across documents."""
        ablation = ablation or AblationConfig()
        if not ablation.conflict_detection:
            return ConflictDetectionResult(has_conflicts=False, total_comparisons=0)

        claims = self._extract_normalized_claims(evidence_chunks)
        comparisons: List[ConflictComparison] = []
        confirmed: List[ConflictComparison] = []
        possible: List[ConflictComparison] = []
        supported: List[ConflictComparison] = []
        not_comparable: List[ConflictComparison] = []

        # Compare claim pairs across documents (or chunks with different provenance)
        for i in range(len(claims)):
            for j in range(i + 1, len(claims)):
                c1 = claims[i]
                c2 = claims[j]

                # Focus primarily on cross-document or different page comparisons
                if c1.document_id == c2.document_id and c1.page_number == c2.page_number:
                    continue

                is_comp, rationale, differing_dims = self.assess_claim_comparability(c1, c2)
                if not is_comp:
                    comp = ConflictComparison(
                        claim_a=c1,
                        claim_b=c2,
                        status="NOT_COMPARABLE",
                        differing_dimensions=differing_dims,
                        explanation=f"Statements are not directly comparable: {rationale}",
                        comparability_rationale=rationale
                    )
                    not_comparable.append(comp)
                    comparisons.append(comp)
                    continue

                # Check for numerical values in claims (e.g. 5ms vs 50ms)
                nums1 = re.findall(r'(\d+(?:\.\d+)?)', c1.value)
                nums2 = re.findall(r'(\d+(?:\.\d+)?)', c2.value)
                has_number_conflict = False
                has_number_match = False
                if nums1 and nums2:
                    if nums1 == nums2:
                        has_number_match = True
                    else:
                        has_number_conflict = True

                val_sim = fuzz.token_set_ratio(c1.value.lower(), c2.value.lower())

                # Check for semantic negation/contradiction
                v1_lower = c1.value.lower()
                v2_lower = c2.value.lower()
                has_negation_conflict = (
                    (" not " in v1_lower and " not " not in v2_lower) or
                    (" not " in v2_lower and " not " not in v1_lower) or
                    ("cannot " in v1_lower and "cannot " not in v2_lower) or
                    ("cannot " in v2_lower and "cannot " not in v1_lower) or
                    ("lossless" in v1_lower and "lossy" in v2_lower) or
                    ("lossy" in v1_lower and "lossless" in v2_lower)
                )

                # 1. CONFIRMED_CONFLICT: Comparable scope/conditions, same predicate, but mutually exclusive/contradictory numbers or assertions
                if has_number_conflict or has_negation_conflict or (val_sim < 40 and not has_number_match):
                    comp = ConflictComparison(
                        claim_a=c1,
                        claim_b=c2,
                        status="CONFIRMED_CONFLICT",
                        differing_dimensions=["value"],
                        explanation=f"Direct conflict detected on '{c1.subject}': '{c1.document_name}' (p. {c1.page_number}) asserts '{c1.value}', whereas '{c2.document_name}' (p. {c2.page_number}) asserts '{c2.value}' under identical conditions.",
                        comparability_rationale=rationale
                    )
                    confirmed.append(comp)

                # 2. SUPPORTED: Same subject, predicate, and agreeing values or numbers
                elif has_number_match or val_sim >= 75:
                    comp = ConflictComparison(
                        claim_a=c1,
                        claim_b=c2,
                        status="SUPPORTED",
                        differing_dimensions=[],
                        explanation=f"Statements in '{c1.document_name}' (p. {c1.page_number}) and '{c2.document_name}' (p. {c2.page_number}) mutually corroborate that {c1.subject} {c1.predicate} {c1.value}.",
                        comparability_rationale=rationale
                    )
                    supported.append(comp)

                # 3. POSSIBLE_CONFLICT: Mild discrepancy or ambiguous predicate/value variance
                else:
                    comp = ConflictComparison(
                        claim_a=c1,
                        claim_b=c2,
                        status="POSSIBLE_CONFLICT",
                        differing_dimensions=["value/definition"],
                        explanation=f"Potential discrepancy on '{c1.subject}': values '{c1.value}' and '{c2.value}' differ and may reflect differing baseline definitions or scopes.",
                        comparability_rationale=rationale
                    )
                    possible.append(comp)

                comparisons.append(comp)

        has_conf = len(confirmed) > 0 or len(possible) > 0
        warning_msg = None
        if confirmed:
            warning_msg = f"WARNING: {len(confirmed)} confirmed cross-document conflict(s) detected between retrieved sources. Inspect Conflict Detection panel."
        elif possible:
            warning_msg = f"NOTICE: {len(possible)} possible cross-document discrepancy(ies) detected across sources."

        return ConflictDetectionResult(
            has_conflicts=has_conf,
            total_comparisons=len(comparisons),
            confirmed_conflicts=confirmed,
            possible_conflicts=possible,
            supported_pairs=supported,
            not_comparable_pairs=not_comparable,
            summary_warning=warning_msg
        )

    async def execute_auditable_query(
        self,
        request: ResearchQueryRequest
    ) -> AuditableAnswer:
        """Full end-to-end page-aware verifiable RAG execution."""
        ablation = request.ablation_config or AblationConfig()
        audit_id = f"audit_{uuid.uuid4().hex[:12]}"
        
        doc_names = request.document_names or request.document_ids or []
        evidence_chunks, trace = await self.retrieve_evidence_with_trace(
            query=request.query,
            doc_names=doc_names,
            top_k=8,
            ablation=ablation
        )

        # Generate Grounded LLM Response
        full_tokens = []
        async for token, _, _ in rag_engine.stream_rag_reply(
            query=request.query,
            doc_names=doc_names,
            response_mode=request.response_mode or "balanced"
        ):
            full_tokens.append(token)

        raw_answer = "".join(full_tokens)
        clean_answer = re.sub(r'<think>.*?</think>', '', raw_answer, flags=re.DOTALL).strip()

        # Step A: Normalize any overconfident document-wide absence assertions to conservative phrasing
        clean_answer = self.normalize_absence_assertions(clean_answer)

        # Step B: Check for insufficient evidence response
        is_insufficient = self.is_insufficient_evidence_response(clean_answer)

        if is_insufficient:
            evidence_status = "INSUFFICIENT_EVIDENCE"
            claims = []
            verif_summary = {
                "total_claims": 0,
                "verified_claims": 0,
                "unsupported_claims": 0,
                "faithfulness_score": 1.0,
                "evidence_status": "INSUFFICIENT_EVIDENCE"
            }
            trace.citation_assignment = []
            trace.verification_result = verif_summary
        else:
            evidence_status = "SUPPORTED"
            # Claim-Level Citation Verification
            claims, verif_summary = self.verify_citations_and_claims(
                answer=clean_answer,
                evidence_chunks=evidence_chunks,
                ablation=ablation
            )
            verif_summary["evidence_status"] = "SUPPORTED"
            trace.citation_assignment = [c.model_dump() for c in claims]
            trace.verification_result = verif_summary

        # Step C: Cross-Document Conflict Detection
        conflicts = self.detect_cross_document_conflicts(
            evidence_chunks=evidence_chunks,
            ablation=ablation
        )

        auditable_answer = AuditableAnswer(
            query=request.query,
            concise_grounded_answer=clean_answer,
            claims=claims,
            evidence=evidence_chunks,
            trace=trace,
            conflicts=conflicts,
            ablation_config=ablation,
            audit_id=audit_id,
            created_at=datetime.now().isoformat(),
            evidence_status=evidence_status
        )

        # Cache in memory and persist in MongoDB
        self.audit_cache[audit_id] = auditable_answer
        try:
            db = await get_db()
            await db["research_audits"].insert_one({
                "audit_id": audit_id,
                "query": request.query,
                "answer": clean_answer,
                "record": auditable_answer.model_dump(),
                "created_at": datetime.now()
            })
        except Exception as db_err:
            print(f"[AUDIT] Non-critical: Failed to save audit record: {db_err}")

        return auditable_answer


# Global Singleton Instance
research_engine = ResearchRAGEngine()


# ─────────────────────────────────────────────────────────────────────────────
# 3. RESEARCH FASTAPI ROUTER
# ─────────────────────────────────────────────────────────────────────────────
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

research_router = APIRouter(prefix="/api/research", tags=["Research Verifiable RAG"])


@research_router.post("/query", response_model=AuditableAnswer)
async def api_research_query(request: ResearchQueryRequest):
    """Execute page-aware verifiable RAG with evidence tracing, citation verification, and conflict detection."""
    try:
        return await research_engine.execute_auditable_query(request)
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Research query error: {str(e)}") from e


@research_router.post("/retrieve")
async def api_retrieve_evidence(request: EvidenceRetrieveRequest):
    """Retrieve page-aware evidence chunks and observable retrieval trace without invoking LLM."""
    try:
        doc_names = request.document_names or request.document_ids or []
        evidence, trace = await research_engine.retrieve_evidence_with_trace(
            query=request.query,
            doc_names=doc_names,
            top_k=request.top_k or 8,
            ablation=request.ablation_config
        )
        return {
            "query": request.query,
            "evidence_count": len(evidence),
            "evidence": [e.model_dump() for e in evidence],
            "trace": trace.model_dump()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evidence retrieval error: {str(e)}") from e


@research_router.get("/trace/{trace_id}")
async def api_get_trace(trace_id: str):
    """Retrieve an observable retrieval & evidence trace by trace ID."""
    # Check in-memory cache first
    for answer in research_engine.audit_cache.values():
        if answer.trace.trace_id == trace_id:
            return answer.trace.model_dump()

    # Check MongoDB research_audits
    db = await get_db()
    audit_rec = await db["research_audits"].find_one({"record.trace.trace_id": trace_id})
    if audit_rec and "record" in audit_rec and "trace" in audit_rec["record"]:
        return audit_rec["record"]["trace"]

    raise HTTPException(status_code=404, detail=f"Retrieval trace '{trace_id}' not found.")


@research_router.post("/verify-citations")
async def api_verify_citations(request: VerifyCitationsRequest):
    """Verify factual claims in an answer against provided evidence chunks with exact passage citations."""
    try:
        citations, summary = research_engine.verify_citations_and_claims(
            answer=request.answer,
            evidence_chunks=request.evidence_chunks,
            confidence_threshold=request.confidence_threshold or 0.40
        )
        return {
            "citations": [c.model_dump() for c in citations],
            "summary": summary
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Citation verification error: {str(e)}") from e


@research_router.post("/detect-conflicts")
async def api_detect_conflicts(request: DetectConflictsRequest):
    """Perform multi-dimensional cross-document conflict detection across retrieved evidence or document sets."""
    try:
        evidence = request.evidence_chunks or []
        if not evidence and (request.document_ids or request.document_names or request.query):
            doc_names = request.document_names or request.document_ids or []
            q = request.query or "main findings and key metrics"
            evidence, _ = await research_engine.retrieve_evidence_with_trace(
                query=q,
                doc_names=doc_names,
                top_k=12
            )

        result = research_engine.detect_cross_document_conflicts(evidence_chunks=evidence)
        return result.model_dump()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Conflict detection error: {str(e)}") from e


@research_router.get("/audit/{audit_id}")
@research_router.get("/audit/{audit_id}/export")
async def api_export_audit(audit_id: str, format: str = Query("json", pattern="^(json|markdown)$")):
    """Export an auditable research record in machine-readable JSON or publication-ready Markdown format."""
    # Check in-memory cache
    audit = research_engine.audit_cache.get(audit_id)
    if not audit:
        db = await get_db()
        rec = await db["research_audits"].find_one({"audit_id": audit_id})
        if rec and "record" in rec:
            audit = AuditableAnswer(**rec["record"])

    if not audit:
        raise HTTPException(status_code=404, detail=f"Audit record '{audit_id}' not found.")

    if format == "json":
        return audit.model_dump()

    # Markdown Export Generation
    md_lines = [
        f"# RESEARCH AUDIT RECORD: {audit.audit_id}",
        f"**Timestamp:** {audit.created_at}",
        f"**Query:** {audit.query}",
        f"**Evidence Status:** {audit.evidence_status}",
        "",
        "## Grounded Answer",
        audit.concise_grounded_answer,
        "",
        "## Claim-Level Citation Verification",
    ]
    if audit.evidence_status == "INSUFFICIENT_EVIDENCE" or not audit.claims:
        md_lines.append("*No factual claims requiring verification (Status: INSUFFICIENT_EVIDENCE).*")
    else:
        md_lines.extend([
            "| Claim # | Claim Text | Status | Document | Page | Confidence | Exact Supporting Passage / Reason |",
            "|---|---|---|---|---|---|---|"
        ])
        for c in audit.claims:
            doc_str = c.document_name or "N/A"
            page_str = str(c.page_number) if c.page_number is not None else "N/A"
            passage_str = (c.exact_supporting_passage or c.unsupported_reason or "").replace("\n", " ").replace("|", "\\|")[:120]
            md_lines.append(f"| {c.claim_id} | {c.claim_text.replace('|', '\\|')[:60]} | **{c.status}** | {doc_str} | {page_str} | {c.confidence_score} | {passage_str} |")

    md_lines.extend([
        "",
        "## Retrieved Observable Evidence",
        "| Chunk ID | Document | Page | Score | Method | Exact Preserved Passage |",
        "|---|---|---|---|---|---|"
    ])
    for ev in audit.evidence:
        snip = ev.source_text.replace("\n", " ").replace("|", "\\|")[:120]
        md_lines.append(f"| {ev.chunk_id} | {ev.document_name} | {ev.page_number} | {ev.retrieval_score} | {ev.retrieval_method} | {snip} |")

    md_lines.extend([
        "",
        "## Cross-Document Conflict Analysis",
        f"- Has Conflicts: {audit.conflicts.has_conflicts}",
        f"- Total Comparisons: {audit.conflicts.total_comparisons}",
        f"- Confirmed Conflicts: {len(audit.conflicts.confirmed_conflicts)}",
        f"- Possible Conflicts: {len(audit.conflicts.possible_conflicts)}",
        f"- Supported Corroborations: {len(audit.conflicts.supported_pairs)}",
        f"- Not Comparable (Differing scopes/dates): {len(audit.conflicts.not_comparable_pairs)}"
    ])
    if audit.conflicts.confirmed_conflicts:
        md_lines.append("\n### Confirmed Conflicts:")
        for cc in audit.conflicts.confirmed_conflicts:
            md_lines.append(f"- **{cc.claim_a.subject}**: {cc.explanation}")

    if audit.conflicts.not_comparable_pairs:
        md_lines.append("\n### Not Comparable Dimensions:")
        for nc in audit.conflicts.not_comparable_pairs[:5]:
            md_lines.append(f"- **{nc.claim_a.subject}**: {nc.explanation}")

    md_lines.extend([
        "",
        "## Retrieval & Evidence Trace",
        f"- Route: {audit.trace.selected_retrieval_route}",
        f"- Intent: {audit.trace.detected_intent}",
        f"- Documents Searched: {', '.join(audit.trace.documents_searched)}"
    ])

    return PlainTextResponse(content="\n".join(md_lines), media_type="text/markdown")


@research_router.post("/audit/export")
async def api_export_audit_post(request: AuditExportRequest):
    """POST endpoint for audit export."""
    return await api_export_audit(audit_id=request.audit_id, format=request.format or "json")


@research_router.get("/audits")
async def api_list_audits(limit: int = 50):
    """List recent research audit records."""
    db = await get_db()
    cursor = db["research_audits"].find({}, {
        "audit_id": 1,
        "query": 1,
        "created_at": 1,
        "record.conflicts.has_conflicts": 1,
        "record.conflicts.confirmed_conflicts": 1,
        "record.trace.selected_retrieval_route": 1,
        "record.trace.documents_searched": 1,
        "record.claims.status": 1,
        "record.evidence_status": 1
    }).sort("created_at", -1).limit(limit)
    items = await cursor.to_list(length=limit)
    formatted = []
    for it in items:
        rec = it.get("record") or {}
        trace = rec.get("trace") or {}
        conflicts = rec.get("conflicts") or {}
        claims = rec.get("claims") or []

        # Documents
        docs = trace.get("documents_searched") or []

        # Verification status
        evidence_status = rec.get("evidence_status")
        if evidence_status == "INSUFFICIENT_EVIDENCE":
            v_status = "INSUFFICIENT_EVIDENCE"
        elif claims:
            supported = sum(1 for c in claims if c.get("status") in ("SUPPORTED", "VERIFIED"))
            if supported == len(claims):
                v_status = "VERIFIED"
            elif supported > 0:
                v_status = "PARTIAL"
            else:
                v_status = "UNSUPPORTED"
        else:
            v_status = "UNVERIFIED"

        # Conflict status
        has_conflicts = bool(conflicts.get("has_conflicts"))
        c_status = "CONFLICT DETECTED" if has_conflicts else "NO CONFLICTS"

        # Timestamp
        raw_time = it.get("created_at")
        time_str = raw_time.strftime("%b %d, %Y %I:%M %p") if isinstance(raw_time, datetime) else str(raw_time or "")

        formatted.append({
            "_id": str(it["_id"]),
            "audit_id": it.get("audit_id"),
            "query": it.get("query"),
            "documents": docs,
            "verification_status": v_status,
            "conflict_status": c_status,
            "has_conflicts": has_conflicts,
            "timestamp": time_str,
            "created_at": str(raw_time) if raw_time else "",
            "route": trace.get("selected_retrieval_route", "hybrid_rrf"),
            "record": rec
        })
    return {"audits": formatted}


@research_router.delete("/audits")
async def api_clear_audits():
    """Clear all research audit records from the database and memory cache."""
    try:
        db = await get_db()
        result = await db["research_audits"].delete_many({})
        deleted_count = result.deleted_count if result else 0
        research_engine.audit_cache.clear()
        return {
            "success": True,
            "deleted_count": deleted_count,
            "message": f"Successfully cleared {deleted_count} research audit record(s)."
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to clear research audits: {str(e)}") from e

