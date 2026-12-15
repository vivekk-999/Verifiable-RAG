# Page-Aware Verifiable RAG with Retrieval & Evidence Tracing and Cross-Document Conflict Detection

Research-grade document intelligence system built on FastAPI, LangChain, MongoDB, and Groq.

## System Architecture

The system transitions traditional RAG into a verifiable research prototype with:
- **Page-Aware Evidence Model**: Preserves exact verbatim source passages, document IDs, chunk IDs, page numbers, and similarity metrics.
- **Observable Retrieval & Evidence Trace**: Transparently logs intent detection, TOC routing, BM25 candidates, dense candidates, and RRF fusion without exposing private chain-of-thought tokens.
- **Claim-Level Citation Verification**: Validates each generated factual claim against retrieved evidence passages, flagging ungrounded claims as `UNSUPPORTED`.
- **Cross-Document Conflict Detection**: Compares claims across 8 dimensions (subject, predicate, value, units, date/version, population, jurisdiction, conditions) and classifies relations into `SUPPORTED`, `POSSIBLE_CONFLICT`, `CONFIRMED_CONFLICT`, or `NOT_COMPARABLE`.
- **Auditable Answer Records**: Generates complete exportable audit records in JSON or Markdown format.
- **Ablation Framework**: Allows granular runtime switching of individual components for reproducible ablation studies.

---

## Running the Application

### 1. Backend Server
```bash
cd backend
source venv/bin/activate 
pip install -r requirements.txt
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
Backend API will be active at `http://127.0.0.1:8000`.
Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### 2. Frontend Development Server
```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Frontend research workspace will be available at `http://127.0.0.1:5173`.

---

## Research Evaluation Benchmark

The system includes a 15-question evaluation dataset (`evaluation_dataset.json`) to empirically measure:
1. System A: Dense RAG Baseline
2. System B: BM25 + Dense RRF Baseline
3. System C: Proposed Page-Aware Verifiable RAG

### Run Comparative Benchmark
```bash
cd backend
./venv/bin/python run_research_evaluation.py --system all
```

### Run an Individual Baseline
```bash
./venv/bin/python run_research_evaluation.py --system baseline_a
./venv/bin/python run_research_evaluation.py --system baseline_b
./venv/bin/python run_research_evaluation.py --system proposed
```

---

## Ablation Experiments

Run reproducible ablation experiments by selectively disabling individual modules:

```bash
cd backend

# Disable Page-Aware Retrieval
./venv/bin/python run_research_evaluation.py --ablate page_aware_retrieval

# Disable TOC / Chapter Routing
./venv/bin/python run_research_evaluation.py --ablate toc_routing

# Disable Hybrid Retrieval (Dense only)
./venv/bin/python run_research_evaluation.py --ablate hybrid_retrieval

# Disable Claim Citation Verification
./venv/bin/python run_research_evaluation.py --ablate citation_verification

# Disable Cross-Document Conflict Detection
./venv/bin/python run_research_evaluation.py --ablate conflict_detection

# Disable Retrieval & Evidence Tracing
./venv/bin/python run_research_evaluation.py --ablate evidence_tracing
```

---

## Automated Test Suites

```bash
cd backend
./venv/bin/pytest test_research_verifiable_rag.py -v
./venv/bin/python test_rag_pipeline_fixes.py
```
