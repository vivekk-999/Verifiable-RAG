# Known Design Limitations & Constraints

## 1. Technical Honesty Statement

While **VERIFIABLE RAG** significantly improves grounding, auditability, and conflict detection compared to standard generative RAG architectures, it is not an omniscient or infallible theorem prover. 

This document provides a transparent, technically rigorous accounting of the architectural limitations, heuristics, and boundaries of the current system.

---

## 2. Specific Technical Limitations

### 2.1 Heuristic & Structured Conflict Detection vs. Formal Verification
- **Current Approach**: Conflict analysis relies on extracting Subject-Predicate-Value (S-P-V) triples, normalized through dependency parsing, regex patterns, and rapidfuzz string similarity thresholds.
- **Limitation**: This is a statistical and heuristic extraction pipeline, **not a formal logic theorem prover** (such as Z3 or Coq). Nuanced semantic contradictions involving complex modal logic (e.g., *"might happen under condition A"* vs *"rarely occurs under condition A"*), counterfactuals, or temporal tense shifts may evade detection or require human adjudication.

### 2.2 Lexical & Token-Set Similarity Thresholds
- **Current Approach**: Claim verification uses composite evidence support (combining word overlap, token-set similarity, and partial matching against a calibrated 0.40 confidence threshold with polarity verification) between generated claim sentences and retrieved evidence chunks.
- **Limitation**: While token-set matching prevents hallucinations from receiving high scores, edge cases exist:
  - Complex paraphrases using completely distinct vocabulary without lexical overlap may receive a `PARTIAL` or `UNSUPPORTED` score despite being conceptually accurate.
  - Negations embedded in subordinate clauses can occasionally obscure polarity detection if phrasing is overly convoluted.

### 2.3 Retrieval Quality Bound to Top-K Scope
- **Current Approach**: Dense and BM25 retrievers return the top-K highest-ranked chunks (default $K=8$).
- **Limitation**: The language model and verification engine operate exclusively on the retrieved chunks. If relevant information in a 500-page document is omitted from the top-K retrieved chunks (e.g., due to low keyword overlap or high embedding dispersion), the model cannot synthesize it.

### 2.4 Evidence Absence vs. Global Document Absence
- **Current Approach**: When a query cannot be answered from retrieved evidence, the system outputs an `INSUFFICIENT_EVIDENCE` state and normalizes assertions to state that no relevant discussion was found in the retrieved evidence.
- **Limitation**: Absence from the retrieved evidence chunks **does not prove global document absence**. A query might touch on a concept mentioned in an unretrieved page. The system conservatively refuses to assert document-wide absence, but users must understand that `INSUFFICIENT_EVIDENCE` reflects the state of the retrieved evidence rather than an exhaustive proof of non-existence across the entire physical file.

### 2.5 LLM Answer Verification Dependency
- **Current Approach**: The LLM generates a grounded natural language answer, which is subsequently decomposed into claims and verified.
- **Limitation**: The generative model remains probabilistic. While the verification stage flags unsupported claims with red/yellow badges, the initial generation is still susceptible to phrasing quirks or subtle inferences that stretch beyond the verbatim text.

### 2.6 External Model Provider & Rate Limits
- **Current Approach**: In interactive workspaces, LLM generation leverages Groq's API (`openai/gpt-oss-120b` with automated fallback to `qwen/qwen3.8-27b`), whereas the research benchmark was standardized on local Ollama (`qwen3:8b`) to prevent cloud rate-limit failures.
- **Limitation**: Third-party API quotas, tokens-per-day (TPD) restrictions, and rate limits (HTTP 429) can impact availability during heavy continuous usage. While fallback routing and client backoff mitigate outages, on-premise dedicated LLM deployment would be required for strict SLA guarantees.

### 2.7 Evaluation Dataset Scale
- **Current Approach**: The system was tested on real document suites (`Context Engineering.pdf`, `Diffusion Models.pdf`) with verified empirical queries and edge-case conflict scenarios.
- **Limitation**: The current verification suite is a targeted release-QA set rather than a massive automated benchmark (e.g., RGB, CRUD, or Multi-Hop QA consisting of tens of thousands of automated pairs). Performance on specialized domain corpora (e.g., legal statutes or complex biomedical trial protocols) has not been exhaustively benchmarked.
