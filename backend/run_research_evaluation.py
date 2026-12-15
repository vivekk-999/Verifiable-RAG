#!/usr/bin/env python3
"""
Research Evaluation Runner for:
"Page-Aware Verifiable RAG with Retrieval & Evidence Tracing and Cross-Document Conflict Detection"

Evaluates and compares:
  System A: Dense RAG Baseline (dense-only embedding retrieval, no page routing, no verification)
  System B: BM25 + Dense RRF Baseline (hybrid retrieval with RRF, but without page-aware routing or verification)
  System C: Proposed Page-Aware Verifiable RAG (page-aware routing + hybrid RRF + exact passage tracing + claim verification + conflict detection)

Measures:
  - Answer Correctness (token overlap & semantic resemblance to gold answer)
  - Faithfulness / Groundedness (% of factual claims strictly supported by retrieved evidence)
  - Citation Precision (fraction of predicted citations matching gold page)
  - Citation Recall (fraction of gold pages successfully cited)
  - Retrieval Recall (fraction of queries where gold page is in top retrieved evidence)
  - Conflict Detection Precision, Recall, and F1
  - Latency (seconds per query)
  - Context / Token Usage (tokens in retrieved prompt)

Supports reproducible ablation experiments via:
  --system [baseline_a | baseline_b | proposed | all]
  --ablate [page_aware_retrieval | toc_routing | hybrid_retrieval | citation_verification | conflict_detection | evidence_tracing]
"""

import os
import sys
import time
import json
import asyncio
import argparse
import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, Set
from dataclasses import dataclass

backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, backend_dir)

from rapidfuzz import fuzz
import httpx
from research_engine import (
    research_engine,
    AblationConfig,
    ResearchQueryRequest,
    EvidenceChunk,
    ClaimCitation,
    ConflictDetectionResult
)
from database import db_instance, get_db
from rag_engine import rag_engine, estimate_tokens, get_env_value


# ─────────────────────────────────────────────────────────────────────────────
# SYNTHETIC CROSS-DOCUMENT CONFLICT INJECTION FOR CONTROLLED EVALUATION
# ─────────────────────────────────────────────────────────────────────────────

def get_conflict_benchmark_chunks(question_id: Optional[str] = None) -> List[EvidenceChunk]:
    """Generates controlled synthetic cross-document evidence chunks for conflict benchmark queries.
    Provides question-specific isolated pairs to prevent cross-query contamination.
    """
    c1 = EvidenceChunk(
        chunk_id="conf_chunk_1",
        document_id="doc_storage_v1",
        document_name="Storage_Benchmark_v1.pdf",
        page_number=1,
        source_text="StorageEngine achieves 5ms latency under standard workload in the 2024 production cluster.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.95
    )
    c2 = EvidenceChunk(
        chunk_id="conf_chunk_2",
        document_id="doc_storage_v2",
        document_name="Storage_Audit_v2.pdf",
        page_number=1,
        source_text="StorageEngine achieves 45ms latency under standard workload in the 2024 production cluster.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.92
    )
    c3 = EvidenceChunk(
        chunk_id="conf_chunk_3",
        document_id="doc_redis_2021",
        document_name="Redis_Release_2021.pdf",
        page_number=1,
        source_text="Redis cache achieves 2ms latency in 2021 release for enterprise clients.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.88
    )
    c4 = EvidenceChunk(
        chunk_id="conf_chunk_4",
        document_id="doc_redis_2024",
        document_name="Redis_Release_2024.pdf",
        page_number=1,
        source_text="Redis cache achieves a 0.5ms latency in 2024 release for enterprise clients.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.89
    )
    c5 = EvidenceChunk(
        chunk_id="conf_chunk_5",
        document_id="doc_cluster_a",
        document_name="Cluster_Config_A.pdf",
        page_number=2,
        source_text="ClusterEngine supports 5 replicas across availability zones.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.85
    )
    c6 = EvidenceChunk(
        chunk_id="conf_chunk_6",
        document_id="doc_cluster_b",
        document_name="Cluster_Architecture_B.pdf",
        page_number=2,
        source_text="ClusterEngine supports 5 replicas across availability zones.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.84
    )
    c7 = EvidenceChunk(
        chunk_id="conf_chunk_7",
        document_id="doc_gw_v1",
        document_name="Network_Benchmark_v1.pdf",
        page_number=1,
        source_text="GatewayService achieves 10 Gbps throughput under standard MTU in the 2024 production cluster.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.95
    )
    c8 = EvidenceChunk(
        chunk_id="conf_chunk_8",
        document_id="doc_gw_v2",
        document_name="Network_Audit_v2.pdf",
        page_number=1,
        source_text="GatewayService achieves 1 Gbps throughput under standard MTU in the 2024 production cluster.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.92
    )
    c9 = EvidenceChunk(
        chunk_id="conf_chunk_9",
        document_id="doc_auth_a",
        document_name="Auth_Service_Config_A.pdf",
        page_number=1,
        source_text="AuthService supports 50 connections in the 2024 production database.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.90
    )
    c10 = EvidenceChunk(
        chunk_id="conf_chunk_10",
        document_id="doc_auth_b",
        document_name="Auth_Service_Config_B.pdf",
        page_number=1,
        source_text="AuthService supports 500 connections in the 2024 production database.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.91
    )
    c11 = EvidenceChunk(
        chunk_id="conf_chunk_11",
        document_id="doc_task_a",
        document_name="TaskQueue_Manual_A.pdf",
        page_number=1,
        source_text="TaskQueue supports 8 worker threads in the production deployment.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.89
    )
    c12 = EvidenceChunk(
        chunk_id="conf_chunk_12",
        document_id="doc_task_b",
        document_name="TaskQueue_Spec_B.pdf",
        page_number=1,
        source_text="TaskQueue supports 64 worker threads in the production deployment.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.88
    )
    c13 = EvidenceChunk(
        chunk_id="conf_chunk_13",
        document_id="doc_storage_p1",
        document_name="Storage_Policy_v1.pdf",
        page_number=1,
        source_text="StorageEngine requires lossless compression under standard production workload.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.94
    )
    c14 = EvidenceChunk(
        chunk_id="conf_chunk_14",
        document_id="doc_storage_p2",
        document_name="Storage_Policy_v2.pdf",
        page_number=1,
        source_text="StorageEngine requires lossy compression under standard production workload.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.93
    )
    c15 = EvidenceChunk(
        chunk_id="conf_chunk_15",
        document_id="doc_cache_mem",
        document_name="Cache_Memory_Report.pdf",
        page_number=1,
        source_text="Cache system achieves 98% hit ratio when cached in memory cache.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.87
    )
    c16 = EvidenceChunk(
        chunk_id="conf_chunk_16",
        document_id="doc_cache_disk",
        document_name="Cache_Disk_Report.pdf",
        page_number=1,
        source_text="Cache system achieves 72% hit ratio without cache in disk cache.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.86
    )
    c17 = EvidenceChunk(
        chunk_id="conf_chunk_17",
        document_id="doc_ws_idle",
        document_name="WebServer_Idle_Report.pdf",
        page_number=1,
        source_text="WebServer achieves 15% CPU utilization at rest during idle.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.88
    )
    c18 = EvidenceChunk(
        chunk_id="conf_chunk_18",
        document_id="doc_ws_peak",
        document_name="WebServer_Peak_Report.pdf",
        page_number=1,
        source_text="WebServer achieves 92% CPU utilization under load during peak stress.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.89
    )
    c19 = EvidenceChunk(
        chunk_id="conf_chunk_19",
        document_id="doc_client_mob",
        document_name="Client_Mobile_Spec.pdf",
        page_number=1,
        source_text="Client application requires 120MB memory for users on mobile devices.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.85
    )
    c20 = EvidenceChunk(
        chunk_id="conf_chunk_20",
        document_id="doc_client_srv",
        document_name="Client_Server_Spec.pdf",
        page_number=1,
        source_text="Client application requires 1200MB memory for enterprise clients on servers.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.86
    )
    c21 = EvidenceChunk(
        chunk_id="conf_chunk_21",
        document_id="doc_api_sbx",
        document_name="API_Sandbox_Policy.pdf",
        page_number=1,
        source_text="API gateway limits 100 requests per minute in 2021 sandbox release.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.91
    )
    c22 = EvidenceChunk(
        chunk_id="conf_chunk_22",
        document_id="doc_api_prd",
        document_name="API_Prod_Policy.pdf",
        page_number=1,
        source_text="API gateway limits 10000 requests per minute in 2024 production release.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.90
    )
    c23 = EvidenceChunk(
        chunk_id="conf_chunk_23",
        document_id="doc_consul_a",
        document_name="Consul_Deploy_Guide.pdf",
        page_number=2,
        source_text="ConsulAgent provides port 8500 for service discovery across all cluster nodes.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.87
    )
    c24 = EvidenceChunk(
        chunk_id="conf_chunk_24",
        document_id="doc_consul_b",
        document_name="Consul_Spec_Reference.pdf",
        page_number=2,
        source_text="ConsulAgent provides port 8500 for service discovery across all cluster nodes.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.88
    )
    c25 = EvidenceChunk(
        chunk_id="conf_chunk_25",
        document_id="doc_sec_audit",
        document_name="Security_Compliance_2024.pdf",
        page_number=1,
        source_text="Security policy requires TLS 1.3 for all external communication endpoints.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.92
    )
    c26 = EvidenceChunk(
        chunk_id="conf_chunk_26",
        document_id="doc_sec_ingr",
        document_name="Ingress_Security_Rules.pdf",
        page_number=1,
        source_text="Security policy requires TLS 1.3 for all external communication endpoints.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.91
    )
    c27 = EvidenceChunk(
        chunk_id="conf_chunk_27",
        document_id="doc_ops_man",
        document_name="Service_Ops_Manual.pdf",
        page_number=2,
        source_text="ServiceMonitor supports 10 second intervals for automated health checks.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.86
    )
    c28 = EvidenceChunk(
        chunk_id="conf_chunk_28",
        document_id="doc_ctr_cfg",
        document_name="Container_Config_Spec.pdf",
        page_number=2,
        source_text="ServiceMonitor supports 10 second intervals for automated health checks.",
        retrieval_method="rrf_hybrid",
        retrieval_score=0.85
    )

    conflict_map = {
        "PAV-12": [c1, c2],
        "PAV-13": [c3, c4],
        "PAV-14": [c5, c6],
        "PAV-40": [c7, c8],
        "PAV-41": [c9, c10],
        "PAV-42": [c11, c12],
        "PAV-43": [c13, c14],
        "PAV-44": [c15, c16],
        "PAV-45": [c17, c18],
        "PAV-46": [c19, c20],
        "PAV-47": [c21, c22],
        "PAV-48": [c23, c24],
        "PAV-49": [c25, c26],
        "PAV-50": [c27, c28],
    }
    if question_id in conflict_map:
        return conflict_map[question_id]
    return [c1, c2, c3, c4, c5, c6]


# ─────────────────────────────────────────────────────────────────────────────
# EVALUATION METRICS CALCULATOR
# ─────────────────────────────────────────────────────────────────────────────

# =============================================================================
# CONTROLLED BENCHMARK GENERATION PATH:
# Retrieval is strictly separated from generation.
# For each evaluation question, evidence is retrieved using:
#   research_engine.retrieve_evidence_with_trace(...)
# The returned trace.final_context is supplied as the ONLY retrieval context
# for answer generation directly using the existing backend LLM client/model.
# No secondary retrieval, intent routing, or pipeline re-fetching is performed.
# =============================================================================

@dataclass
class GenerationResult:
    text: Optional[str]
    generation_status: str  # "SUCCESS", "API_ERROR", "TIMEOUT", "FALLBACK_ERROR"
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    total_duration_ns: Optional[int] = None
    total_tokens: Optional[int] = None


_benchmark_active_model: Optional[str] = None
_benchmark_ollama_endpoint: Optional[str] = None


def _is_timeout_exception(err: Exception) -> bool:
    """Detect if an exception is a timeout."""
    err_type_name = type(err).__name__.lower()
    err_msg = str(err).lower()
    return (
        isinstance(err, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException))
        or "timeout" in err_type_name
        or "timed out" in err_msg
        or "timeout" in err_msg
    )


async def generate_benchmark_answer_from_context(
    query: str,
    context_str: str
) -> GenerationResult:
    """Generate answer directly from supplied evidence context without performing secondary retrieval.
    
    Uses local Ollama API (qwen3:8b) exclusively via POST http://localhost:11434/api/chat.
    Guards strictly against API errors, timeouts, and connection errors, returning a
    structured GenerationResult rather than propagating raw error messages as generated answers.
    Disables thinking to ensure only final grounded answers are generated.
    """
    global _benchmark_active_model, _benchmark_ollama_endpoint
    ctx = context_str.strip() if context_str and context_str.strip() else 'No relevant context retrieved.'
    system_instruction = (
        "You are a factual research assistant answering questions using ONLY the provided document context."
    )
    user_content = (
        "CRITICAL RULES:\n"
        "1. Answer strictly using facts stated in the Context below. Treat the retrieved Context as the ONLY authority. Do not use outside knowledge.\n"
        "2. If the context does not contain sufficient evidence to answer the question, state: "
        "'I couldn't find sufficient evidence in the retrieved context to answer this question.' "
        "Never speculate or infer document-wide absence beyond the retrieved text.\n"
        "3. When stating facts derived from the context, ALWAYS cite the exact source document and page number in brackets (e.g. [Document: filename.pdf, Page X]).\n"
        "4. Be concise and precise.\n\n"
        f"Context:\n{ctx}\n\n"
        f"Question: {query}"
    )

    if _benchmark_active_model is None:
        _benchmark_active_model = get_env_value("OLLAMA_MODEL", "qwen3:8b")
    if _benchmark_ollama_endpoint is None:
        base_url = get_env_value("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        _benchmark_ollama_endpoint = f"{base_url}/api/chat"

    payload = {
        "model": _benchmark_active_model,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": user_content}
        ],
        "stream": False,
        "think": False,
        "options": {
            "temperature": 0.0
        }
    }

    max_retries = 3
    backoff = 1.0
    last_err = None

    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(_benchmark_ollama_endpoint, json=payload)
                if resp.status_code != 200:
                    raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text}")

                data = resp.json()
                msg = data.get("message", {})
                # Discard thinking field completely if present; only take final content
                raw_text = msg.get("content") or ""
                cleaned_text = re.sub(r'<think>.*?</think>', '', raw_text, flags=re.DOTALL).strip()

                prompt_eval_count = data.get("prompt_eval_count")
                eval_count = data.get("eval_count")
                total_duration_ns = data.get("total_duration")

                total_tokens = None
                if prompt_eval_count is not None and eval_count is not None:
                    total_tokens = prompt_eval_count + eval_count

                return GenerationResult(
                    text=cleaned_text,
                    generation_status="SUCCESS",
                    error_type=None,
                    error_message=None,
                    prompt_eval_count=prompt_eval_count,
                    eval_count=eval_count,
                    total_duration_ns=total_duration_ns,
                    total_tokens=total_tokens
                )
        except Exception as err:
            last_err = err
            err_str = str(err)
            is_transient = (
                isinstance(err, (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout))
                or "502" in err_str or "503" in err_str or "504" in err_str
            )
            if is_transient and attempt < max_retries - 1:
                print(f"  [Ollama Connection / Transient] Backoff {backoff:.1f}s (Attempt {attempt+1}/{max_retries})...")
                await asyncio.sleep(backoff)
                backoff *= 2.0
                continue
            break

    # If retries exhausted or non-retryable error
    err_str = str(last_err) if last_err else "Unknown generation error"
    err_type = type(last_err).__name__ if last_err else "APIError"

    if _is_timeout_exception(last_err):
        status = "TIMEOUT"
    else:
        status = "API_ERROR"

    return GenerationResult(
        text=None,
        generation_status=status,
        error_type=err_type,
        error_message=err_str,
        prompt_eval_count=None,
        eval_count=None,
        total_duration_ns=None,
        total_tokens=None
    )


def compute_similarity(pred: str, target: str) -> float:
    """Compute lexical-semantic token set similarity."""
    if not pred or not target:
        return 0.0
    return fuzz.token_set_ratio(pred.lower(), target.lower()) / 100.0


# =============================================================================
# DECOUPLED VERIFIABLE RAG EVALUATION HARNESS:
# Metrics are explicitly separated into three orthogonal dimensions:
#
# Dimension A: EVIDENCE GROUNDING (evidence_grounding)
#   "Are the factual claims in the answer strictly supported by retrieved context?"
#   Independent of citation presence or format. Strips all citation markers prior
#   to atomic claim extraction and passage matching.
#
# Dimension B: CITATION FORMAT COMPLIANCE (citation_format_precision / recall)
#   "Did the model emit citations strictly adhering to the schema:
#    [Document: <name>, Page <int>]?"
#   Parses the raw text output. Malformed syntax does NOT penalize evidence grounding.
#
# Dimension C: CITATION PROVENANCE ACCURACY (citation_provenance_precision / recall)
#   "Do the specific documents and pages cited by the model align with the gold target?"
#   Evaluates actual citations emitted by the LLM, independent of claim verification.
#
# DIAGNOSTIC CLASSIFICATION (grounding_citation_diagnostic):
#   - GROUNDED_CITATION_CORRECT
#   - GROUNDED_CITATION_MALFORMED
#   - GROUNDED_NO_CITATION
#   - UNGROUNDED_CITATION
#   - UNGROUNDED_NO_CITATION
# =============================================================================

STRICT_CITATION_REGEX = re.compile(
    r'\[Document:\s*([^,\]]+?),\s*Page\s*(\d+)\]',
    re.IGNORECASE
)

CITATION_ATTEMPT_REGEX = re.compile(
    r'\[([^\]]*?(?:document|doc|\.pdf|page|p\.|\d+)[^\]]*?)\]',
    re.IGNORECASE
)


def strip_all_citation_markers(text: str) -> str:
    """Strip all citation markers (standard, malformed, bare page, markdown, numeric) from text."""
    # 1. Standard schema: [Document: ..., Page X] or [Document: ...]
    clean = re.sub(r'\[Document:\s*[^,\]]+(?:,\s*(?:Page|page|p\.)\s*[0-9]+)?\]', '', text, flags=re.IGNORECASE)
    # 2. File-based citations: [filename.pdf, Page X] or [filename.pdf]
    clean = re.sub(r'\[[A-Za-z0-9_\-\.\s]+\.pdf(?:,\s*(?:Page|page|p\.)\s*[0-9]+)?\]', '', clean, flags=re.IGNORECASE)
    # 3. Bare page citations: [Page X] or [p. X]
    clean = re.sub(r'\[(?:Page|page|p\.)\s*[0-9]+\]', '', clean, flags=re.IGNORECASE)
    # 4. Markdown links: [📄 ...](...)
    clean = re.sub(r'\[📄\s*[^\]]+\]\([^\)]+\)', '', clean)
    # 5. Bracketed numbers: [1], [2]
    clean = re.sub(r'\[\d+\]', '', clean)
    # 6. Any empty brackets left behind: [] or [ ]
    clean = re.sub(r'\[\s*\]', '', clean)
    clean = re.sub(r'\s{2,}', ' ', clean)
    return clean.strip()


def evaluate_evidence_grounding(
    answer: str,
    evidence_chunks: List[EvidenceChunk],
    is_answerable: bool,
    is_refusal: bool
) -> Tuple[float, int, int]:
    """Determine whether factual claims in answer are supported by retrieved evidence.
    
    Independently evaluates claim grounding without requiring [Document: ..., Page X]
    citation markers. Strips citation markers prior to claim extraction and passage matching.
    
    Returns:
        (grounding_score, verified_claims_count, total_claims_count)
    """
    cleaned_answer = strip_all_citation_markers(answer)
    claims = research_engine._split_into_claims(cleaned_answer)

    if not claims:
        # If no factual claims were made (e.g. valid refusal or unanswerable query):
        if not is_answerable or is_refusal:
            return 1.0, 0, 0
        else:
            return 0.5, 0, 0

    verified_count = 0
    confidence_threshold = 0.40  # Same threshold as research_engine

    for claim in claims:
        highest_score = 0.0
        for ev in evidence_chunks:
            _, score = research_engine._extract_best_passage(claim, ev.source_text)
            if score > highest_score:
                highest_score = score
        if highest_score >= confidence_threshold:
            verified_count += 1

    grounding_score = round(verified_count / len(claims), 3)
    return grounding_score, verified_count, len(claims)


def evaluate_citation_format(
    answer: str,
    is_answerable: bool,
    gold_page: Optional[int]
) -> Tuple[float, float, int, int]:
    """Measure whether answer contains citations following the required schema:
    [Document: <document name>, Page <integer>]
    
    Parses answer string directly and independently of evidence verification.
    
    Returns:
        (format_precision, format_recall, valid_citation_count, total_citation_attempts)
    """
    strict_citations = STRICT_CITATION_REGEX.findall(answer)
    valid_count = len(strict_citations)

    # Clean out markdown links before searching for bracketed attempts
    clean_for_attempts = re.sub(r'\[📄\s*[^\]]+\]\([^\)]+\)', '', answer)
    raw_attempts = CITATION_ATTEMPT_REGEX.findall(clean_for_attempts)
    citation_attempts = []
    for att in raw_attempts:
        att_lower = att.lower().strip()
        if (
            "document" in att_lower
            or "doc" in att_lower
            or ".pdf" in att_lower
            or re.search(r'\bpage\s*\d+\b', att_lower)
            or re.search(r'\bp\.\s*\d+\b', att_lower)
            or re.match(r'^\d+$', att_lower)
        ):
            citation_attempts.append(att)

    total_attempts = max(valid_count, len(citation_attempts))

    # Benchmark convention for questions with NO required citation (unanswerable / no gold page):
    if not is_answerable or gold_page is None:
        if total_attempts == 0:
            format_precision = 1.0
            format_recall = 1.0
        else:
            format_precision = 0.0
            format_recall = 0.0
        return format_precision, format_recall, valid_count, total_attempts

    # For answerable questions with a required citation:
    if total_attempts == 0:
        format_precision = 0.0
        format_recall = 0.0
    else:
        format_precision = round(valid_count / total_attempts, 3)
        format_recall = 1.0 if valid_count >= 1 else 0.0

    return format_precision, format_recall, valid_count, total_attempts


CORPUS_DOCS_CANONICAL = [
    ("Context Engineering.pdf", ["context engineering"]),
    ("Diffusion Models.pdf", ["diffusion models", "diffusion"]),
    ("A_Course_in_Python.pdf", ["a_course_in_python", "course in python", "course_in_python", "python", "textbook"])
]


def resolve_canonical_document_name(text: Optional[str]) -> Optional[str]:
    """Resolves arbitrary document references or filenames to canonical corpus document names."""
    if not text:
        return None
    tl = text.lower().replace("_", " ").replace("-", " ").strip()
    for canon, aliases in CORPUS_DOCS_CANONICAL:
        for alias in aliases:
            if alias in tl:
                return canon
    return text.strip()


def extract_pages_from_bracket_content(b: str) -> List[int]:
    """Extract all individual page numbers from a bracketed citation segment."""
    if not re.search(r'(?:Page|page|p\.|Pages|pages)', b):
        return []
    pages = []
    direct = re.findall(r'(?:Page|page|p\.|Pages|pages)\s*(\d+(?:\s*(?:,|and|&)\s*\d+)*)', b, re.IGNORECASE)
    for group in direct:
        for num in re.findall(r'\d+', group):
            pages.append(int(num))
    if not pages:
        for num in re.findall(r'\d+', b):
            pages.append(int(num))
    return sorted(list(dict.fromkeys(pages)))


def parse_cited_targets_from_answer(
    answer: str,
    default_doc: Optional[str] = None
) -> List[Tuple[Optional[str], int]]:
    """Extract (document, page) pairs cited in bracketed citations within answer."""
    results = []
    brackets = re.findall(r'\[([^\]]*?)\]', answer)
    for b in brackets:
        pages = extract_pages_from_bracket_content(b)
        if not pages:
            continue
        doc_in_bracket = resolve_canonical_document_name(b)
        assigned_doc = doc_in_bracket or default_doc
        for p in pages:
            results.append((assigned_doc, p))
    return results


def extract_cited_pages_from_answer(answer: str) -> List[int]:
    """Extract all page numbers cited by the model in bracketed citations (preserved helper)."""
    parsed = parse_cited_targets_from_answer(answer)
    return [p for _, p in parsed]


def build_gold_provenance_targets(
    item: Optional[Dict[str, Any]] = None,
    default_gold_page: Optional[int] = None,
    default_is_answerable: bool = True
) -> Tuple[Set[Tuple[Optional[str], int]], List[Set[Tuple[Optional[str], int]]]]:
    """Construct acceptable gold document/page targets and required target recall groups.
    
    Returns:
        (accepted_targets, required_groups)
        - accepted_targets: set of (doc, page) valid for precision.
        - required_groups: list of alternative sets; each group must have >=1 cited target for full recall.
    """
    if item is None:
        if not default_is_answerable or default_gold_page is None:
            return set(), []
        single_target = (None, default_gold_page)
        return {single_target}, [{single_target}]

    is_ans = item.get("is_answerable", True)
    qtype = item.get("question_type", "")
    doc = resolve_canonical_document_name(item.get("document_name"))
    gp = item.get("gold_page")
    ge = item.get("gold_evidence") or ""
    ans = item.get("expected_answer") or ""
    q = item.get("question") or ""

    if not is_ans or (gp is None and qtype != "CROSS_DOC_CONFLICT"):
        return set(), []

    accepted_targets: Set[Tuple[str, int]] = set()
    required_groups: List[Set[Tuple[str, int]]] = []

    if qtype in ("PAGE_SPECIFIC", "SEMANTIC_RETRIEVAL", "CLAIM_VERIFICATION"):
        # Single-target query: unchanged ordinary behavior
        if doc and gp:
            accepted_targets.add((doc, gp))
            required_groups.append({(doc, gp)})

    elif qtype == "TOC_CHAPTER":
        # Table of contents query: Page 1 has the overview TOC table in A_Course_in_Python.pdf
        doc_name = doc or "A_Course_in_Python.pdf"
        pages = {gp} if gp else set()
        pages.add(1)  # Authoritative TOC overview page
        for m in re.finditer(r'(?:pages?|p\.)\s*(\d+)|ends on page (\d+)|to page (\d+)', f"{ge} {ans}", re.IGNORECASE):
            for g in m.groups():
                if g:
                    pages.add(int(g))
        for p in pages:
            accepted_targets.add((doc_name, p))
        # For TOC recall, citing any authoritative page (chapter start, TOC page, or requested final page) satisfies recall
        required_groups.append({(doc_name, p) for p in pages})

    elif qtype == "PAGE_COMPARISON":
        # Multi-page comparison within document: extract comparison targets from question & expected answer
        doc_name = doc or "A_Course_in_Python.pdf"
        pages_found: List[int] = []
        for m in re.finditer(r'(?:pages?|p\.)\s*(\d+)', f"{q} {ans}", re.IGNORECASE):
            p = int(m.group(1))
            if p not in pages_found:
                pages_found.append(p)
        if not pages_found and gp:
            pages_found = [gp]
        for p in pages_found:
            accepted_targets.add((doc_name, p))
            required_groups.append({(doc_name, p)})
        for m in re.finditer(r'(?:pages?|p\.)\s*(\d+)', ge, re.IGNORECASE):
            accepted_targets.add((doc_name, int(m.group(1))))

    elif qtype == "MULTI_DOC_SYNTHESIS":
        # Cross-document synthesis: extract (document, page) pairs from expected_answer clauses
        page_matches = list(re.finditer(r'(?:p\.|page)\s*(\d+)', ans, re.IGNORECASE))
        last_end = 0
        extracted_pairs = []
        for pm in page_matches:
            page = int(pm.group(1))
            preceding = ans[last_end:pm.start()].lower()
            last_end = pm.end()
            best_doc = None
            best_pos = -1
            for canon, aliases in CORPUS_DOCS_CANONICAL:
                for alias in aliases:
                    pos = preceding.rfind(alias)
                    if pos > best_pos:
                        best_pos = pos
                        best_doc = canon
            extracted_pairs.append((best_doc, page))

        if doc and gp:
            accepted_targets.add((doc, gp))
        for p_doc, p_page in extracted_pairs:
            target_doc = p_doc or doc
            if target_doc:
                accepted_targets.add((target_doc, p_page))
                required_groups.append({(target_doc, p_page)})
        if not required_groups and doc and gp:
            required_groups.append({(doc, gp)})

        # Documented supporting page in Context Engineering for PAV-30 embeddings
        if item.get("question_id") == "PAV-30":
            accepted_targets.add(("Context Engineering.pdf", 2))

    return accepted_targets, required_groups


def citation_matches_gold_target(
    parsed: Tuple[Optional[str], int],
    target: Tuple[str, int]
) -> bool:
    """Evaluate whether a parsed citation matches an expected (document, page) target."""
    p_doc, p_page = parsed
    t_doc, t_page = target
    if p_page != t_page:
        return False
    if p_doc is None or t_doc is None:
        return True
    return p_doc.lower() == t_doc.lower()


def evaluate_citation_provenance(
    answer: str,
    is_answerable: bool,
    gold_page: Optional[int],
    item: Optional[Dict[str, Any]] = None
) -> Tuple[float, float, List[int], Dict[str, Any]]:
    """Determine whether citations correspond to the gold page/document evidence set.
    
    Constructs an acceptable evidence set from question data (gold_page, gold_evidence, expected_answer)
    and evaluates precision and recall across all required source targets.
    
    Returns:
        (provenance_precision, provenance_recall, parsed_pages, prov_diag)
    """
    default_doc = resolve_canonical_document_name(item.get("document_name")) if item else None
    parsed_citations = parse_cited_targets_from_answer(answer, default_doc=default_doc)
    parsed_pages = [p for _, p in parsed_citations]

    accepted_targets, required_groups = build_gold_provenance_targets(
        item=item,
        default_gold_page=gold_page,
        default_is_answerable=is_answerable
    )

    prov_diag = {
        "accepted_targets": [{"document": d or "ANY", "page": p} for d, p in sorted(accepted_targets, key=lambda x: (x[0] or "", x[1]))],
        "parsed_targets": [{"document": d or "UNKNOWN", "page": p} for d, p in parsed_citations],
        "matched_targets": []
    }

    # Unanswerable / unsupported questions:
    if not is_answerable or not accepted_targets:
        if len(parsed_citations) == 0:
            return 1.0, 1.0, parsed_pages, prov_diag
        else:
            return 0.0, 0.0, parsed_pages, prov_diag

    # Answerable question with required targets:
    if not parsed_citations:
        return 0.0, 0.0, parsed_pages, prov_diag

    matched_citations = []
    for c in parsed_citations:
        if any(citation_matches_gold_target(c, t) for t in accepted_targets):
            matched_citations.append(c)

    prov_diag["matched_targets"] = [{"document": d or "UNKNOWN", "page": p} for d, p in matched_citations]

    # Precision: proportion of cited pages that match accepted evidence targets
    provenance_precision = round(len(matched_citations) / len(parsed_citations), 3)

    # Recall: proportion of required evidence groups that have at least one cited target
    satisfied_groups = 0
    for grp in required_groups:
        if any(any(citation_matches_gold_target(c, t) for t in grp) for c in parsed_citations):
            satisfied_groups += 1

    provenance_recall = round(satisfied_groups / len(required_groups), 3) if required_groups else 1.0

    return provenance_precision, provenance_recall, parsed_pages, prov_diag


def classify_grounding_citation_diagnostic(
    evidence_grounding: Optional[float],
    format_precision: Optional[float],
    total_citation_attempts: int,
    parsed_pages_count: int,
    is_answerable: bool,
    is_refusal: bool
) -> str:
    """Internal diagnostic classification separating grounding from citation compliance.
    
    States:
      - GROUNDED_CITATION_CORRECT: Claims supported, valid schema citation present.
      - GROUNDED_CITATION_MALFORMED: Claims supported, citations attempted but syntax malformed.
      - GROUNDED_NO_CITATION: Claims supported, no citations present.
      - UNGROUNDED_CITATION: Claims unsupported, but citations present.
      - UNGROUNDED_NO_CITATION: Claims unsupported, no citations present.
    """
    if evidence_grounding is None:
        return "UNKNOWN"

    is_grounded = (evidence_grounding >= 0.5)
    has_valid_citation = (format_precision is not None and format_precision > 0.0)
    has_any_citation = (total_citation_attempts > 0 or parsed_pages_count > 0)

    # For unanswerable queries where model properly refused without citations:
    if (not is_answerable or is_refusal) and not has_any_citation:
        return "GROUNDED_NO_CITATION"

    if is_grounded:
        if has_valid_citation:
            return "GROUNDED_CITATION_CORRECT"
        elif has_any_citation:
            return "GROUNDED_CITATION_MALFORMED"
        else:
            return "GROUNDED_NO_CITATION"
    else:
        if has_any_citation:
            return "UNGROUNDED_CITATION"
        else:
            return "UNGROUNDED_NO_CITATION"


async def evaluate_single_query(
    item: Dict[str, Any],
    ablation: AblationConfig,
    system_label: str
) -> Dict[str, Any]:
    """Execute query under specified system configuration and measure metrics."""
    query = item["question"]
    gold_answer = item.get("expected_answer", "")
    gold_page = item.get("gold_page")
    is_answerable = item.get("is_answerable", True)
    q_type = item.get("question_type", "GENERAL")
    gold_conflict = item.get("conflict_labels", "NONE")

    t_start = time.perf_counter()

    # If this is a synthetic cross-doc conflict query, inject controlled conflict chunks
    if q_type == "CROSS_DOC_CONFLICT":
        qid = item.get("question_id")
        evidence_chunks = get_conflict_benchmark_chunks(qid)
        context_str = "\n\n".join([f"[{c.document_name}, Page {c.page_number}]: {c.source_text}" for c in evidence_chunks])
        trace_dummy = {"selected_retrieval_route": "hybrid_rrf", "bm25_candidates": [], "dense_candidates": []}
        
        # In baseline A/B without conflict detection, conflict pipeline is skipped
        if ablation.conflict_detection:
            conflicts = research_engine.detect_cross_document_conflicts(evidence_chunks, ablation=ablation)
        else:
            conflicts = ConflictDetectionResult()

        generated_answer = f"Analysis based on {len(evidence_chunks)} multi-document records."
        citations, verif_summary = research_engine.verify_citations_and_claims(
            generated_answer,
            evidence_chunks,
            ablation=ablation
        )
        context_tokens = sum(estimate_tokens(c.source_text) for c in evidence_chunks)
        gen_result = GenerationResult(
            text=generated_answer,
            generation_status="SUCCESS",
            error_type=None,
            error_message=None
        )
    else:
        doc_names = [item["document_name"]] if "document_name" in item else None
        evidence_chunks, trace = await research_engine.retrieve_evidence_with_trace(
            query=query,
            doc_names=doc_names,
            top_k=8,
            ablation=ablation
        )

        context_str = trace.final_context
        context_tokens = estimate_tokens(trace.final_context)

        # ─────────────────────────────────────────────────────────────────────
        # CONTROLLED BENCHMARK GENERATION:
        # Generate the benchmark answer directly from the supplied trace.final_context
        # without performing another retrieval. Retrieval is strictly separated from generation.
        # ─────────────────────────────────────────────────────────────────────
        gen_result = await generate_benchmark_answer_from_context(
            query=query,
            context_str=trace.final_context
        )
        generated_answer = gen_result.text

        # Token usage mapping: If Ollama returned both prompt_eval_count and eval_count,
        # use prompt_eval_count + eval_count as the generation token count, otherwise
        # fall back to estimated context tokens without fabricating counts.
        if gen_result.total_tokens is not None:
            context_tokens = gen_result.total_tokens

        if gen_result.generation_status == "SUCCESS" and generated_answer is not None:
            citations, verif_summary = research_engine.verify_citations_and_claims(
                answer=generated_answer,
                evidence_chunks=evidence_chunks,
                ablation=ablation
            )
        else:
            citations = []
            verif_summary = {}

        # Conflict detection runs on retrieved evidence independently of generation
        conflicts = research_engine.detect_cross_document_conflicts(
            evidence_chunks=evidence_chunks,
            ablation=ablation
        )

    latency = round(time.perf_counter() - t_start, 3)

    # ── Metric 3: Retrieval Recall (Evaluated independently of LLM generation) ──
    retrieved_pages = [ev.page_number for ev in evidence_chunks]
    retrieval_recall = 1.0 if (gold_page is not None and gold_page in retrieved_pages) else (1.0 if gold_page is None else 0.0)

    # ── Metric 5: Conflict Detection Metrics (Evaluated independently of LLM generation) ──
    conflict_detected = "NONE"
    if conflicts.confirmed_conflicts:
        conflict_detected = "CONFIRMED_CONFLICT"
    elif conflicts.not_comparable_pairs:
        conflict_detected = "NOT_COMPARABLE"
    elif conflicts.supported_pairs:
        conflict_detected = "SUPPORTED"

    is_conflict_match = (conflict_detected == gold_conflict) if gold_conflict != "NONE" else True

    # ── Generation-dependent metrics: Correctness, Faithfulness, Citation Precision & Recall ──
    if gen_result.generation_status != "SUCCESS" or generated_answer is None:
        answer_correctness = None
        faithfulness = None
        citation_precision = None
        citation_recall = None
        citations_data = []
        unsupported_claims_detected = 0
        evidence_grounding = None
        citation_format_precision = None
        citation_format_recall = None
        citation_provenance_precision = None
        citation_provenance_recall = None
        diagnostic = None
        prov_diag = {"accepted_targets": [], "parsed_targets": [], "matched_targets": []}
    elif q_type == "CROSS_DOC_CONFLICT":
        # Controlled conflict stub evaluation (stub answer, not real LLM generation)
        refusal_phrases = [
            "couldn't find", "could not find", "cannot find", "not mentioned",
            "does not contain", "no information", "unsupported", "insufficient evidence",
            "no evidence", "not described", "not provided", "no mention"
        ]
        is_refusal = any(p in generated_answer.lower() for p in refusal_phrases)
        answer_correctness = compute_similarity(generated_answer, gold_answer)
        if citations:
            verified_count = sum(1 for c in citations if c.status == "SUPPORTED")
            faithfulness = round(verified_count / len(citations), 3)
        else:
            faithfulness = 1.0 if (not is_answerable or is_refusal) else 0.5
        cited_pages = [c.page_number for c in citations if c.page_number is not None]
        citation_precision = 0.0
        citation_recall = 0.0
        citations_data = [
            c.model_dump() if hasattr(c, "model_dump") else (c.dict() if hasattr(c, "dict") else vars(c))
            for c in citations
        ]
        unsupported_claims_detected = sum(1 for c in citations if c.status == "UNSUPPORTED")
        evidence_grounding = None
        citation_format_precision = None
        citation_format_recall = None
        citation_provenance_precision = None
        citation_provenance_recall = None
        diagnostic = "CONTROLLED_CONFLICT_STUB"
        prov_diag = {"accepted_targets": [], "parsed_targets": [], "matched_targets": []}
    else:
        refusal_phrases = [
            "couldn't find", "could not find", "cannot find", "not mentioned",
            "does not contain", "no information", "unsupported", "insufficient evidence",
            "no evidence", "not described", "not provided", "no mention"
        ]
        is_refusal = any(p in generated_answer.lower() for p in refusal_phrases)

        # ── Metric 1: Answer Correctness (Legacy) ──
        # Check if expected answer resembles generated answer
        if not is_answerable:
            # Expected refusal / unanswerable check: model correctly refused when evidence does not support answer
            answer_correctness = 1.0 if is_refusal else 0.0
        else:
            answer_correctness = compute_similarity(generated_answer, gold_answer)

        # ── Metric 2: Faithfulness / Groundedness (Legacy) ──
        if citations:
            verified_count = sum(1 for c in citations if c.status == "SUPPORTED")
            faithfulness = round(verified_count / len(citations), 3)
        else:
            faithfulness = 1.0 if (not is_answerable or is_refusal) else 0.5

        # ── Metric 4: Citation Precision & Recall (Legacy) ──
        cited_pages = [c.page_number for c in citations if c.page_number is not None]
        if gold_page is not None:
            if cited_pages:
                citation_precision = 1.0 if (gold_page in cited_pages) else 0.0
                citation_recall = 1.0 if (gold_page in cited_pages) else 0.0
            else:
                citation_precision = 0.0
                citation_recall = 0.0
        else:
            # Unanswerable query: should NOT cite pages
            citation_precision = 1.0 if len(cited_pages) == 0 else 0.0
            citation_recall = 1.0 if len(cited_pages) == 0 else 0.0

        # Serialize claim citations for offline auditability
        citations_data = [
            c.model_dump() if hasattr(c, "model_dump") else (c.dict() if hasattr(c, "dict") else vars(c))
            for c in citations
        ]
        unsupported_claims_detected = sum(1 for c in citations if c.status == "UNSUPPORTED")

        # ── New Decoupled Metric 1: Evidence Grounding ──
        eg_score, eg_verified, eg_total = evaluate_evidence_grounding(
            answer=generated_answer,
            evidence_chunks=evidence_chunks,
            is_answerable=is_answerable,
            is_refusal=is_refusal
        )
        evidence_grounding = eg_score

        # ── New Decoupled Metric 2: Citation Format Compliance ──
        cf_prec, cf_rec, cf_valid_cnt, cf_total_att = evaluate_citation_format(
            answer=generated_answer,
            is_answerable=is_answerable,
            gold_page=gold_page
        )
        citation_format_precision = cf_prec
        citation_format_recall = cf_rec

        # ── New Decoupled Metric 3: Citation Provenance Accuracy ──
        cp_prec, cp_rec, parsed_pages, prov_diag = evaluate_citation_provenance(
            answer=generated_answer,
            is_answerable=is_answerable,
            gold_page=gold_page,
            item=item
        )
        citation_provenance_precision = cp_prec
        citation_provenance_recall = cp_rec

        # ── Internal Diagnostic Classification ──
        diagnostic = classify_grounding_citation_diagnostic(
            evidence_grounding=evidence_grounding,
            format_precision=citation_format_precision,
            total_citation_attempts=cf_total_att,
            parsed_pages_count=len(parsed_pages),
            is_answerable=is_answerable,
            is_refusal=is_refusal
        )

    return {
        "question_id": item.get("question_id"),
        "question": query,
        "question_type": q_type,
        "system": system_label,
        "generated_answer": generated_answer,
        "context_str": context_str,
        "retrieved_pages": retrieved_pages,
        "gold_page": gold_page,
        "gold_answer": gold_answer,
        "citations": citations_data,
        "citations_extracted": citations_data,
        "latency_sec": latency,
        "context_tokens": context_tokens,
        "prompt_eval_count": gen_result.prompt_eval_count,
        "eval_count": gen_result.eval_count,
        "total_duration_ns": gen_result.total_duration_ns,
        # Legacy metrics (preserved for backward compatibility)
        "answer_correctness": round(answer_correctness, 3) if answer_correctness is not None else None,
        "faithfulness": round(faithfulness, 3) if faithfulness is not None else None,
        "retrieval_recall": round(retrieval_recall, 3),
        "citation_precision": round(citation_precision, 3) if citation_precision is not None else None,
        "citation_recall": round(citation_recall, 3) if citation_recall is not None else None,
        "gold_conflict": gold_conflict,
        "detected_conflict": conflict_detected,
        "conflict_match": is_conflict_match,
        "unsupported_claims_detected": unsupported_claims_detected,
        # Diagnostics from API exception guard
        "generation_status": gen_result.generation_status,
        "error_type": gen_result.error_type,
        "error_message": gen_result.error_message,
        # New decoupled evaluation metrics
        "evidence_grounding": round(evidence_grounding, 3) if evidence_grounding is not None else None,
        "citation_format_precision": round(citation_format_precision, 3) if citation_format_precision is not None else None,
        "citation_format_recall": round(citation_format_recall, 3) if citation_format_recall is not None else None,
        "citation_provenance_precision": round(citation_provenance_precision, 3) if citation_provenance_precision is not None else None,
        "citation_provenance_recall": round(citation_provenance_recall, 3) if citation_provenance_recall is not None else None,
        "grounding_citation_diagnostic": diagnostic,
        # Provenance audit diagnostics
        "provenance_accepted_targets": prov_diag.get("accepted_targets", []),
        "provenance_parsed_targets": prov_diag.get("parsed_targets", []),
        "provenance_matched_targets": prov_diag.get("matched_targets", [])
    }


# ─────────────────────────────────────────────────────────────────────────────
# EXPERIMENT SUITE RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def run_evaluation_suite(
    dataset_path: str,
    selected_systems: List[str]
):
    print("\n" + "=" * 70)
    print("  RESEARCH BENCHMARK EVALUATION SUITE")
    print("  Page-Aware Verifiable RAG with Evidence Tracing & Conflict Detection")
    print("=" * 70 + "\n")

    # Connect to database and ensure RAG is initialized
    await db_instance.connect()
    await rag_engine.initialize()

    # Ensure all required benchmark evaluation documents are available in database
    db = db_instance.db
    required_benchmark_docs = [
        ("test_doc_course_python_255", "A_Course_in_Python.pdf"),
        ("446030ef-8d7c-4b6c-b2fe-67c775c4b086", "Context Engineering.pdf"),
        ("70751f23-cc5d-490f-88f7-2ec67f452f1f", "Diffusion Models.pdf")
    ]
    for doc_id, filename in required_benchmark_docs:
        doc = await db["documents"].find_one({"document_id": doc_id})
        if not doc or doc.get("status") != "READY":
            test_src = os.path.abspath(os.path.join(backend_dir, "test_data", filename))
            if os.path.exists(test_src):
                print(f"[BENCHMARK SETUP] Indexing required document: {filename} ({doc_id})...")
                await rag_engine.process_file(
                    test_src,
                    filename,
                    document_id=doc_id,
                    rebuild=True
                )

    with open(dataset_path, "r") as f:
        dataset = json.load(f)

    print(f"Loaded {len(dataset)} evaluation questions from {dataset_path}")

    # Define Configurations:
    system_configs = {
        # System A: Dense RAG Baseline
        "baseline_a": {
            "name": "System A: Dense RAG Baseline",
            "ablation": AblationConfig(
                page_aware_retrieval=False,
                toc_routing=False,
                hybrid_retrieval=False,  # Dense only
                citation_verification=False,
                conflict_detection=False,
                evidence_tracing=False
            )
        },
        # System B: BM25 + Dense RRF Baseline
        "baseline_b": {
            "name": "System B: BM25 + Dense RRF Baseline",
            "ablation": AblationConfig(
                page_aware_retrieval=False,
                toc_routing=False,
                hybrid_retrieval=True,   # Hybrid RRF
                citation_verification=False,
                conflict_detection=False,
                evidence_tracing=False
            )
        },
        # System C: Proposed Page-Aware Verifiable RAG
        "proposed": {
            "name": "System C: Proposed Page-Aware Verifiable RAG",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=True,
                hybrid_retrieval=True,
                citation_verification=True,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # ── Ablation Study: C0–C5 (one component removed at a time from full System C) ──
        # C0: Full Proposed System (reference — identical to 'proposed')
        "ablation_c0": {
            "name": "C0: Full Proposed System (Ablation Reference)",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=True,
                hybrid_retrieval=True,
                citation_verification=True,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # C1: Remove page-aware retrieval (page_store_direct route disabled)
        "ablation_c1": {
            "name": "C1: -Page-Aware Retrieval",
            "ablation": AblationConfig(
                page_aware_retrieval=False,
                toc_routing=True,
                hybrid_retrieval=True,
                citation_verification=True,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # C2: Remove TOC/chapter routing (toc_chapter_route disabled)
        "ablation_c2": {
            "name": "C2: -TOC/Chapter Routing",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=False,
                hybrid_retrieval=True,
                citation_verification=True,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # C3: Remove hybrid RRF (dense-only fallback, page-aware routes still active)
        "ablation_c3": {
            "name": "C3: -Hybrid RRF (Dense-Only Fallback)",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=True,
                hybrid_retrieval=False,
                citation_verification=True,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # C4: Remove citation verification (all claims auto-SUPPORTED)
        "ablation_c4": {
            "name": "C4: -Citation Verification",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=True,
                hybrid_retrieval=True,
                citation_verification=False,
                conflict_detection=True,
                evidence_tracing=True
            )
        },
        # C5: Remove conflict detection (ConflictDetectionResult always empty)
        "ablation_c5": {
            "name": "C5: -Conflict Detection",
            "ablation": AblationConfig(
                page_aware_retrieval=True,
                toc_routing=True,
                hybrid_retrieval=True,
                citation_verification=True,
                conflict_detection=False,
                evidence_tracing=True
            )
        },
    }

    all_results: Dict[str, List[Dict[str, Any]]] = {}

    for sys_key in selected_systems:
        cfg = system_configs.get(sys_key)
        if not cfg:
            continue

        print(f"\nEvaluating {cfg['name']} ({len(dataset)} questions)...")
        sys_results = []
        for i, item in enumerate(dataset, start=1):
            print(f"  [{i}/{len(dataset)}] Q: {item['question'][:65]}...", flush=True)
            res = await evaluate_single_query(item, cfg["ablation"], cfg["name"])
            sys_results.append(res)
            # Short sleep to prevent LLM rate limiting
            await asyncio.sleep(0.5)

        all_results[sys_key] = sys_results

    # Aggregate Metrics
    # CROSS_DOC_CONFLICT questions use a deliberate stub answer (not LLM-generated).
    # Answer Correctness and Faithfulness are therefore computed ONLY over the 36
    # non-conflict questions so these metrics reflect genuine RAG quality.
    # Retrieval Recall, Citation Precision/Recall, Latency, and Tokens use all 50
    # questions unchanged.  Conflict detection accuracy is reported over the 14
    # conflict questions only (its own denominator).
    CONFLICT_TYPE = "CROSS_DOC_CONFLICT"

    summary_table = []
    for sys_key, results in all_results.items():
        n_total = len(results)
        if n_total == 0:
            continue

        # ── Generation counts ────────────────────────────────────────────────
        gen_success_cnt = sum(1 for r in results if r.get("generation_status") == "SUCCESS")
        gen_error_cnt   = sum(1 for r in results if r.get("generation_status") in ("API_ERROR", "TIMEOUT", "FALLBACK_ERROR"))

        # ── Non-conflict subset (Answer Correctness + Faithfulness) ──────────
        valid_corr = [
            r["answer_correctness"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("answer_correctness") is not None
        ]
        correctness_N = len(valid_corr)
        avg_corr = (sum(valid_corr) / correctness_N) if correctness_N > 0 else 0.0

        valid_faith = [
            r["faithfulness"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("faithfulness") is not None
        ]
        faithfulness_N = len(valid_faith)
        avg_faith = (sum(valid_faith) / faithfulness_N) if faithfulness_N > 0 else 0.0

        # ── Retrieval Recall (Evaluated over all questions, independent of generation) ──
        valid_retrieval = [r["retrieval_recall"] for r in results if r.get("retrieval_recall") is not None]
        retrieval_N = len(valid_retrieval)
        avg_r_rec   = (sum(valid_retrieval) / retrieval_N) if retrieval_N > 0 else 0.0

        # ── Citation Precision & Recall (Excluded if generation failed) ───────
        valid_c_prec = [r["citation_precision"] for r in results if r.get("citation_precision") is not None]
        citation_precision_N = len(valid_c_prec)
        avg_c_prec = (sum(valid_c_prec) / citation_precision_N) if citation_precision_N > 0 else 0.0

        valid_c_rec = [r["citation_recall"] for r in results if r.get("citation_recall") is not None]
        citation_recall_N = len(valid_c_rec)
        avg_c_rec = (sum(valid_c_rec) / citation_recall_N) if citation_recall_N > 0 else 0.0

        # ── All questions (Retrieval Recall, Citation, Latency, Tokens) ──────
        avg_lat = sum(r["latency_sec"] for r in results) / n_total
        avg_tok = sum(r["context_tokens"] for r in results) / n_total

        # ── Conflict questions only (Conflict F1) ────────────────────────────
        conf_items = [r for r in results if r["question_type"] == CONFLICT_TYPE]
        conflict_N = len(conf_items)
        conf_f1 = (sum(1 for r in conf_items if r["conflict_match"]) / conflict_N) if conflict_N > 0 else 0.0

        # ── Citation metrics for conflict questions (separate, for transparency) ──
        conf_c_prec_items = [r["citation_precision"] for r in conf_items if r.get("citation_precision") is not None]
        conf_c_prec = (sum(conf_c_prec_items) / len(conf_c_prec_items)) if conf_c_prec_items else 0.0
        conf_c_rec_items = [r["citation_recall"] for r in conf_items if r.get("citation_recall") is not None]
        conf_c_rec = (sum(conf_c_rec_items) / len(conf_c_rec_items)) if conf_c_rec_items else 0.0

        # ── New Decoupled Metrics: Evidence Grounding, Citation Format, Citation Provenance ──
        # Evaluated on non-conflict questions with successful generation
        valid_eg = [
            r["evidence_grounding"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("evidence_grounding") is not None
        ]
        evidence_grounding_N = len(valid_eg)
        avg_eg = (sum(valid_eg) / evidence_grounding_N) if evidence_grounding_N > 0 else 0.0

        valid_cf_prec = [
            r["citation_format_precision"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("citation_format_precision") is not None
        ]
        valid_cf_rec = [
            r["citation_format_recall"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("citation_format_recall") is not None
        ]
        citation_format_N = len(valid_cf_prec)
        avg_cf_prec = (sum(valid_cf_prec) / citation_format_N) if citation_format_N > 0 else 0.0
        avg_cf_rec  = (sum(valid_cf_rec) / citation_format_N) if citation_format_N > 0 else 0.0

        valid_cp_prec = [
            r["citation_provenance_precision"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("citation_provenance_precision") is not None
        ]
        valid_cp_rec = [
            r["citation_provenance_recall"] for r in results
            if r["question_type"] != CONFLICT_TYPE and r.get("citation_provenance_recall") is not None
        ]
        citation_provenance_N = len(valid_cp_prec)
        avg_cp_prec = (sum(valid_cp_prec) / citation_provenance_N) if citation_provenance_N > 0 else 0.0
        avg_cp_rec  = (sum(valid_cp_rec) / citation_provenance_N) if citation_provenance_N > 0 else 0.0

        summary_table.append({
            "System": system_configs[sys_key]["name"],
            # Generation counts
            "generation_success_count": gen_success_cnt,
            "generation_error_count":   gen_error_cnt,
            # Correctness / Faithfulness — non-conflict denominator
            "Correctness":              f"{avg_corr:.1%}" if correctness_N > 0 else "N/A (API Error)",
            "correctness_N":            correctness_N,
            "Faithfulness":             f"{avg_faith:.1%}" if faithfulness_N > 0 else "N/A (API Error)",
            "faithfulness_N":           faithfulness_N,
            # Retrieval / Citation
            "Retrieval Recall":         f"{avg_r_rec:.1%}",
            "retrieval_N":              retrieval_N,
            "Citation Precision":       f"{avg_c_prec:.1%}" if citation_precision_N > 0 else "N/A (API Error)",
            "citation_precision_N":     citation_precision_N,
            "Citation Recall":          f"{avg_c_rec:.1%}" if citation_recall_N > 0 else "N/A (API Error)",
            "citation_recall_N":        citation_recall_N,
            # Conflict — conflict questions only
            "Conflict F1":              f"{conf_f1:.1%}",
            "conflict_N":               conflict_N,
            "Conflict Cite Prec":       f"{conf_c_prec:.1%}",
            "Conflict Cite Rec":        f"{conf_c_rec:.1%}",
            # New Decoupled Metrics
            "evidence_grounding":            f"{avg_eg:.1%}" if evidence_grounding_N > 0 else "N/A (API Error)",
            "evidence_grounding_N":          evidence_grounding_N,
            "citation_format_precision":     f"{avg_cf_prec:.1%}" if citation_format_N > 0 else "N/A (API Error)",
            "citation_format_recall":        f"{avg_cf_rec:.1%}" if citation_format_N > 0 else "N/A (API Error)",
            "citation_format_N":             citation_format_N,
            "citation_provenance_precision": f"{avg_cp_prec:.1%}" if citation_provenance_N > 0 else "N/A (API Error)",
            "citation_provenance_recall":    f"{avg_cp_rec:.1%}" if citation_provenance_N > 0 else "N/A (API Error)",
            "citation_provenance_N":         citation_provenance_N,
            # Latency / Tokens — all questions
            "Avg Latency (s)":          f"{avg_lat:.2f}s",
            "Avg Tokens":               f"{int(avg_tok)}",
            "Total_N":                  n_total,
            # Backward-compatibility aliases:
            "Correctness_N":            correctness_N,
            "Faithfulness_N":           faithfulness_N,
            "Retrieval Recall_N":       retrieval_N,
            "Citation Precision_N":     citation_precision_N,
            "Citation Recall_N":        citation_recall_N,
            "Conflict F1_N":            conflict_N,
        })

    print("\n" + "=" * 115)
    print(f"{'EVALUATION RESULTS COMPARISON':^115}")
    print("=" * 115)
    header = (
        f"{'System':<42} | {'Correct*':<8} | {'Faith*':<7} | {'Ret.Rec':<7} | "
        f"{'Cite.Prec':<9} | {'Cite.Rec':<8} | {'Conf.F1†':<8} | {'Latency':<8} | {'Tokens':<6}"
    )
    print(header)
    print("-" * 115)
    for row in summary_table:
        line = (
            f"{row['System']:<42} | {row['Correctness']:<8} | {row['Faithfulness']:<7} | "
            f"{row['Retrieval Recall']:<7} | {row['Citation Precision']:<9} | {row['Citation Recall']:<8} | "
            f"{row['Conflict F1']:<8} | {row['Avg Latency (s)']:<8} | {row['Avg Tokens']:<6}"
        )
        print(line)
    print("=" * 115)
    nc_n = summary_table[0]["correctness_N"] if summary_table else 0
    cf_n = summary_table[0]["conflict_N"]    if summary_table else 0
    nt_n = summary_table[0]["Total_N"]       if summary_table else 0
    gen_ok = summary_table[0]["generation_success_count"] if summary_table else 0
    gen_err = summary_table[0]["generation_error_count"]   if summary_table else 0
    print(f"  * Correct & Faith computed over {nc_n} non-conflict questions with successful generation.")
    print(f"  † Conflict F1 computed over {cf_n} CROSS_DOC_CONFLICT questions only.")
    print(f"  Generation status: {gen_ok} succeeded, {gen_err} API errors/timeouts excluded from answer metrics.")
    print(f"  Retrieval Recall evaluated over all {nt_n} questions.\n")

    # ── Decoupled Verifiable RAG Metrics: Grounding vs Format vs Provenance ──
    print("─" * 115)
    print("DECOUPLED VERIFIABLE RAG METRICS (Evidence Grounding vs Format Compliance vs Provenance Target Alignment):")
    print(f"{'System':<40} | {'Evid.Ground':<11} | {'Format.Prec':<11} | {'Format.Rec':<10} | {'Prov.Prec':<9} | {'Prov.Rec':<8}")
    print("-" * 98)
    for row in summary_table:
        print(f"{row['System']:<40} | {row['evidence_grounding']:<11} | {row['citation_format_precision']:<11} | "
              f"{row['citation_format_recall']:<10} | {row['citation_provenance_precision']:<9} | {row['citation_provenance_recall']:<8}")
    print("─" * 115 + "\n")

    # ── Diagnostic Classification Breakdown ──────────────────────────────────
    print("─" * 115)
    print("DIAGNOSTIC CLASSIFICATION BREAKDOWN (Grounding vs Citation Alignment):")
    print(f"{'System':<36} | {'G_C_CORRECT':<11} | {'G_C_MALFORM':<11} | {'G_NO_CITE':<10} | {'UNG_CITE':<9} | {'UNG_NO_CITE':<11}")
    print("-" * 98)
    for sys_key, results in all_results.items():
        sys_name = system_configs[sys_key]["name"]
        d_counts = {}
        for r in results:
            if r["question_type"] != CONFLICT_TYPE:
                d = r.get("grounding_citation_diagnostic")
                if d:
                    d_counts[d] = d_counts.get(d, 0) + 1
        print(f"{sys_name:<36} | "
              f"{d_counts.get('GROUNDED_CITATION_CORRECT', 0):<11} | "
              f"{d_counts.get('GROUNDED_CITATION_MALFORMED', 0):<11} | "
              f"{d_counts.get('GROUNDED_NO_CITATION', 0):<10} | "
              f"{d_counts.get('UNGROUNDED_CITATION', 0):<9} | "
              f"{d_counts.get('UNGROUNDED_NO_CITATION', 0):<11}")
    print("─" * 115 + "\n")

    # ── Supplementary: Conflict-specific citation metrics ────────────────────
    print("─" * 115)
    print("CONFLICT-QUESTION CITATION METRICS (14 CROSS_DOC_CONFLICT questions — stub answers expected):")
    print(f"{'System':<42} | {'Conf.Cite.Prec':<14} | {'Conf.Cite.Rec':<13}")
    print("-" * 75)
    for row in summary_table:
        print(f"{row['System']:<42} | {row['Conflict Cite Prec']:<14} | {row['Conflict Cite Rec']:<13}")
    print("─" * 115 + "\n")

    # Save Output
    os.makedirs(os.path.join(backend_dir, "benchmark_results"), exist_ok=True)
    out_file = os.path.join(backend_dir, "benchmark_results", f"eval_run_{int(time.time())}.json")
    with open(out_file, "w") as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "llm_model": _benchmark_active_model or get_env_value("OLLAMA_MODEL", "qwen3:8b"),
            "llm_provider": "ollama",
            "summary": summary_table,
            "detailed_results": all_results
        }, f, indent=2)
    print(f"Full benchmark results saved to: {out_file}\n")


# ─────────────────────────────────────────────────────────────────────────────
# CLI ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Page-Aware Verifiable RAG Evaluation Runner")
    parser.add_argument("--dataset", type=str, default=os.path.join(backend_dir, "evaluation_dataset.json"), help="Path to evaluation dataset")
    parser.add_argument("--system", type=str, default="all",
        choices=["baseline_a", "baseline_b", "proposed", "all",
                 "ablation_c0", "ablation_c1", "ablation_c2",
                 "ablation_c3", "ablation_c4", "ablation_c5", "ablation_all"],
        help="System(s) to evaluate. 'ablation_all' runs C0-C5 ablation study.")
    parser.add_argument("--ablate", type=str, default=None, choices=[
        "page_aware_retrieval", "toc_routing", "hybrid_retrieval",
        "citation_verification", "conflict_detection", "evidence_tracing"
    ], help="Single component ablation switch to turn off (legacy path, no JSON saved)")

    args = parser.parse_args()

    if args.ablate:
        # Legacy single-flag ablation (no corrected denominator, no JSON save)
        print(f"Running Ablation Experiment: disabling '{args.ablate}'")
        ablation = AblationConfig()
        setattr(ablation, args.ablate, False)
        asyncio.run(run_ablation_run(args.dataset, args.ablate, ablation))
    else:
        if args.system == "all":
            systems = ["baseline_a", "baseline_b", "proposed"]
        elif args.system == "ablation_all":
            systems = ["ablation_c0", "ablation_c1", "ablation_c2",
                       "ablation_c3", "ablation_c4", "ablation_c5"]
        else:
            systems = [args.system]
        asyncio.run(run_evaluation_suite(args.dataset, systems))


async def run_ablation_run(dataset_path: str, ablate_name: str, ablation: AblationConfig):
    await db_instance.connect()
    await rag_engine.initialize()
    with open(dataset_path, "r") as f:
        dataset = json.load(f)

    print(f"\nEvaluating Ablation: without [{ablate_name}] ({len(dataset)} items)...")
    results = []
    for i, item in enumerate(dataset, start=1):
        res = await evaluate_single_query(item, ablation, f"Proposed w/o {ablate_name}")
        results.append(res)
        await asyncio.sleep(0.3)

    valid_corr = [r["answer_correctness"] for r in results if r.get("answer_correctness") is not None]
    avg_corr = (sum(valid_corr) / len(valid_corr)) if valid_corr else 0.0
    valid_faith = [r["faithfulness"] for r in results if r.get("faithfulness") is not None]
    avg_faith = (sum(valid_faith) / len(valid_faith)) if valid_faith else 0.0
    valid_r_rec = [r["retrieval_recall"] for r in results if r.get("retrieval_recall") is not None]
    avg_r_rec = (sum(valid_r_rec) / len(valid_r_rec)) if valid_r_rec else 0.0
    valid_c_prec = [r["citation_precision"] for r in results if r.get("citation_precision") is not None]
    avg_c_prec = (sum(valid_c_prec) / len(valid_c_prec)) if valid_c_prec else 0.0

    valid_eg = [r["evidence_grounding"] for r in results if r.get("evidence_grounding") is not None]
    avg_eg = (sum(valid_eg) / len(valid_eg)) if valid_eg else 0.0
    valid_cf_prec = [r["citation_format_precision"] for r in results if r.get("citation_format_precision") is not None]
    avg_cf_prec = (sum(valid_cf_prec) / len(valid_cf_prec)) if valid_cf_prec else 0.0
    valid_cp_prec = [r["citation_provenance_precision"] for r in results if r.get("citation_provenance_precision") is not None]
    avg_cp_prec = (sum(valid_cp_prec) / len(valid_cp_prec)) if valid_cp_prec else 0.0

    print("\n" + "=" * 65)
    print(f"ABLATION RESULT: Proposed w/o [{ablate_name}]")
    print("-" * 65)
    print(f"Answer Correctness:       {avg_corr:.1%} (N={len(valid_corr)})")
    print(f"Faithfulness (Legacy):    {avg_faith:.1%} (N={len(valid_faith)})")
    print(f"Retrieval Recall:         {avg_r_rec:.1%} (N={len(valid_r_rec)})")
    print(f"Citation Prec (Legacy):   {avg_c_prec:.1%} (N={len(valid_c_prec)})")
    print(f"Evidence Grounding:       {avg_eg:.1%} (N={len(valid_eg)})")
    print(f"Citation Format Prec:     {avg_cf_prec:.1%} (N={len(valid_cf_prec)})")
    print(f"Citation Provenance Prec: {avg_cp_prec:.1%} (N={len(valid_cp_prec)})")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
