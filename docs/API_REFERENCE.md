# Verifiable RAG — API Reference

This document details the REST API endpoints implemented in the Verifiable RAG research engine (`backend/research_engine.py`). All routes are prefixed with `/api/research`.

---

## 1. Research Execution Endpoints

### 1.1 `POST /api/research/query`
Executes end-to-end page-aware verifiable RAG, including hybrid retrieval, grounded LLM answer generation, claim-level citation verification, conflict comparability detection, and audit persistence.

- **Request Body**:
  ```json
  {
    "query": "What is Context Engineering?",
    "document_ids": ["Context Engineering.pdf"],
    "document_names": ["Context Engineering.pdf"],
    "response_mode": "balanced",
    "ablation_config": {
      "disable_bm25": false,
      "disable_dense": false,
      "disable_page_store": false,
      "disable_claim_verification": false,
      "disable_conflict_detection": false
    }
  }
  ```

- **Response Body** (`200 OK`):
  ```json
  {
    "query": "What is Context Engineering?",
    "concise_grounded_answer": "**Context Engineering** is the practice...",
    "claims": [
      {
        "claim_text": "Context Engineering provides models with structured inputs.",
        "verification_status": "SUPPORTED",
        "confidence_score": 0.94,
        "matching_chunk_ids": ["chunk_446030ef_8_0"],
        "cited_pages": [8]
      }
    ],
    "evidence": [
      {
        "chunk_id": "chunk_446030ef_8_0",
        "document_id": "446030ef-8d7c-4b6c-b2fe-67c775c4b086",
        "document_name": "Context Engineering.pdf",
        "page_number": 8,
        "text": "Context Engineering is the practice of...",
        "score": 0.032
      }
    ],
    "trace": {
      "trace_id": "trace_4f4055181e8e",
      "query_intent": "MODE_SEMANTIC",
      "bm25_candidates": [...],
      "dense_candidates": [...],
      "rrf_ranked_candidates": [...]
    },
    "conflicts": {
      "has_conflicts": false,
      "comparisons": []
    },
    "audit_id": "audit_2d1cca497a0e",
    "created_at": "2026-09-30T17:54:00.000000",
    "evidence_status": "SUPPORTED"
  }
  ```

---

### 1.2 `POST /api/research/retrieve`
Performs evidence retrieval and observable trace generation **without** invoking the LLM. Ideal for lightweight inspection and ablation studies.

- **Request Body**:
  ```json
  {
    "query": "How does forward diffusion differ from reverse diffusion?",
    "document_names": ["Diffusion Models.pdf"],
    "top_k": 8,
    "ablation_config": null
  }
  ```

- **Response Body** (`200 OK`):
  ```json
  {
    "query": "How does forward diffusion differ from reverse diffusion?",
    "evidence_count": 8,
    "evidence": [...],
    "trace": {
      "trace_id": "trace_...",
      "query_intent": "MODE_SEMANTIC",
      "bm25_candidates": [...],
      "dense_candidates": [...]
    }
  }
  ```

---

### 1.3 `GET /api/research/trace/{trace_id}`
Retrieves a previously computed observable retrieval trace by trace identifier.

- **Parameters**: `trace_id` (string, path parameter)
- **Response Body** (`200 OK`):
  ```json
  {
    "trace_id": "trace_4f4055181e8e",
    "query_intent": "MODE_SEMANTIC",
    "bm25_candidates": [...],
    "dense_candidates": [...],
    "rrf_ranked_candidates": [...],
    "context_tokens": 2840,
    "verification_result": {
      "total_claims": 8,
      "verified_claims": 8,
      "unsupported_claims": 0,
      "faithfulness_score": 1.0,
      "evidence_status": "SUPPORTED"
    }
  }
  ```

---

## 2. Citation Verification & Conflict Analysis

### 2.1 `POST /api/research/verify-citations`
Evaluates an arbitrary text against retrieved evidence chunks to produce atomic claim verifications and faithfulness metrics.

- **Request Body**:
  ```json
  {
    "answer": "LangChain chains language models with tools. It was created in 1980.",
    "evidence": [
      {
        "chunk_id": "c1",
        "document_id": "d1",
        "document_name": "Context Engineering.pdf",
        "page_number": 8,
        "text": "The power of LangChain is to chain the language models with multiple tools.",
        "score": 0.95
      }
    ]
  }
  ```

- **Response Body** (`200 OK`):
  ```json
  {
    "total_claims": 2,
    "verified_claims": 1,
    "unsupported_claims": 1,
    "faithfulness_score": 0.5,
    "evidence_status": "PARTIAL",
    "claims": [
      {
        "claim_text": "LangChain chains language models with tools.",
        "verification_status": "SUPPORTED",
        "confidence_score": 0.88,
        "matching_chunk_ids": ["c1"],
        "cited_pages": [8]
      },
      {
        "claim_text": "It was created in 1980.",
        "verification_status": "UNSUPPORTED",
        "confidence_score": 0.12,
        "matching_chunk_ids": [],
        "cited_pages": []
      }
    ]
  }
  ```

---

### 2.2 `POST /api/research/detect-conflicts`
Analyzes cross-document evidence chunks for direct factual contradictions, filtering out non-comparable claims across differing contexts.

- **Request Body**:
  ```json
  {
    "evidence": [ ... ]
  }
  ```

- **Response Body** (`200 OK`):
  ```json
  {
    "has_conflicts": false,
    "comparisons": [
      {
        "claim_a": {
          "subject": "forward diffusion",
          "predicate": "adds",
          "value": "noise iteratively",
          "conditions": "forward"
        },
        "claim_b": {
          "subject": "reverse diffusion",
          "predicate": "removes",
          "value": "noise iteratively",
          "conditions": "reverse"
        },
        "status": "NOT_COMPARABLE",
        "differing_dimensions": ["conditions"],
        "explanation": "Statements are not directly comparable: Statements evaluate distinct contextual dimensions (forward vs reverse)."
      }
    ],
    "summary_warning": null
  }
  ```

---

## 3. History & Audit Management

### 3.1 `GET /api/research/audits`
Retrieves a projected list of research audit summaries for display in the History workspace.

- **Query Parameters**:
  - `limit`: Integer (default 50, maximum 200).
- **Response Body** (`200 OK`):
  ```json
  [
    {
      "audit_id": "audit_2d1cca497a0e",
      "query": "What is Context Engineering?",
      "concise_grounded_answer": "**Context Engineering** is the practice...",
      "evidence_status": "SUPPORTED",
      "total_claims": 8,
      "verified_claims": 8,
      "has_conflicts": false,
      "document_names": ["Context Engineering.pdf"],
      "created_at": "2026-09-30T17:54:00.000000"
    }
  ]
  ```

---

### 3.2 `GET /api/research/audit/{audit_id}`
Fetches the complete, fully hydrated audit record for a specific research query. Used by the History **Reopen** action to restore the complete workspace state without invoking the language model.

- **Parameters**: `audit_id` (string, path parameter)
- **Response Body** (`200 OK`): Complete `AuditableAnswer` schema (see `POST /api/research/query`).

---

### 3.3 `GET /api/research/audit/{audit_id}/export`
Exports a completed audit record as either raw JSON or formatted GitHub-flavored Markdown.

- **Parameters**:
  - `audit_id`: string (path parameter)
  - `format`: `"json"` or `"markdown"` (query parameter, default `"json"`)
- **Response**:
  - For `format=json`: Application JSON download.
  - For `format=markdown`: Text/markdown file attachment with formatted answer, citations table, evidence cards, and conflict analysis.

---

### 3.4 `DELETE /api/research/audits`
Permanently clears all research audit history records from the database.

- **Safety Guarantee**: Deletes **only** documents in the `research_audits` collection. Source documents, discrete pages, chunks, and vector embeddings in MongoDB are preserved intact.
- **Response Body** (`200 OK`):
  ```json
  {
    "success": true,
    "deleted_count": 5,
    "message": "Cleared 5 research audit records"
  }
  ```
