# Repository Structure & Component Guide

This document maps the actual directory layout and core modules of the **VERIFIABLE RAG** project.

---

## 1. Directory Tree Overview

```
Personal AI Assistant/
├── backend/                        # FastAPI REST API & RAG Engine
│   ├── main.py                     # Application entrypoint & HTTP routes
│   ├── rag_engine.py               # Core 3-tier RAG indexing, retrieval, & streaming
│   ├── research_engine.py          # Verifiable RAG, claim verification & conflicts
│   ├── database.py                 # Async/sync MongoDB client & connection pool
│   ├── local_store.py              # In-memory document & chunk cache
│   ├── evaluation_dataset.json     # Ground-truth evaluation Q&A pairs
│   ├── research_benchmark_suite.py # Automated benchmarking harness
│   ├── run_research_evaluation.py  # Benchmark execution CLI
│   ├── test_api_regression.py      # Automated backend regression test suite
│   ├── test_rag_pipeline_fixes.py  # Unit tests for retrieval fixes
│   ├── test_research_verifiable_rag.py # Unit tests for verifiable pipeline
│   ├── uploads/                    # Physical document file storage
│   ├── requirements.txt            # Python dependencies
│   └── .env                        # Backend environment configuration
│
├── frontend/                       # React (Vite) Single Page Application
│   ├── src/
│   │   ├── main.jsx                # React root mount
│   │   ├── App.jsx                 # Application state, route router & view controller
│   │   ├── api.js                  # Axios client for backend research endpoints
│   │   ├── index.css               # Base CSS reset and tokens
│   │   ├── App.css                 # Application-level structural CSS
│   │   ├── companion.css           # Design tokens, color palette, & typography
│   │   ├── shell.css               # Responsive workspace grid & modal styles
│   │   └── components/             # Reusable UI component modules
│   │       ├── AppHeader.jsx       # Header bar with breadcrumbs & mobile hamburger
│   │       ├── ConfirmDialog.jsx   # Generic confirmation modal (Clear History)
│   │       ├── DocumentsView.jsx   # Document library, details drawer, & page store
│   │       ├── EmptyState.jsx      # Reusable zero-data graphic & label
│   │       ├── ErrorBoundary.jsx   # React error boundary component
│   │       ├── ErrorState.jsx      # Generic error display component
│   │       ├── EvidenceView.jsx    # Evidence chunk inspector list
│   │       ├── HistoryView.jsx     # Research audit table & mobile card stack
│   │       ├── LoadingState.jsx    # Pulsing spinner & loading state
│   │       ├── PageContainer.jsx   # Viewport wrapper & overflow constraint
│   │       ├── PdfViewerModal.jsx  # PDF page viewer modal with deep-linking
│   │       ├── ResearchWorkspace.jsx # Main research query, answer, & inspector UI
│   │       ├── SettingsView.jsx    # System health, diagnostics & orphan cleanup
│   │       ├── Sidebar.jsx         # Collapsible navigation drawer
│   │       ├── ToastNotification.jsx # Ephemeral notification banners
│   │       └── UploadModal.jsx     # Document upload & drag-and-drop modal
│   ├── test_release_qa.mjs         # Headless browser Puppeteer E2E QA suite
│   ├── qa_report.json              # Automated QA test execution results
│   ├── package.json                # Frontend NPM scripts & dependencies
│   └── vite.config.js              # Vite build configuration
│
└── docs/                           # Technical documentation package
    ├── ARCHITECTURE.md             # System architecture & Mermaid diagrams
    ├── EVALUATION.md               # Empirical evaluation & query test results
    ├── TESTING.md                  # Test protocols, responsive viewports & reports
    ├── API_REFERENCE.md            # Research REST API reference
    ├── LIMITATIONS.md              # Technical design limitations & boundaries
    └── PROJECT_STRUCTURE.md        # Repository layout & component inventory
```

---

## 2. Core Backend Modules

- **`backend/research_engine.py`**:
  - Implements `ResearchRAGEngine` class.
  - Generates observable retrieval trace (`RetrievalTrace`) detailing BM25 candidates, dense candidates, and RRF scores.
  - Decomposes LLM responses into atomic claim propositions (`_split_into_claims`).
  - Verifies claims against evidence using fuzzy token-set ratio scoring (`verify_citations_and_claims`).
  - Extracts structured claims and detects cross-document contradictions (`detect_cross_document_conflicts`).
  - Implements the `/api/research/*` router.

- **`backend/rag_engine.py`**:
  - Implements `RAGEngine` class handling document parsing, OCR vision extraction, and text chunking.
  - Maintains 3-tier document indexing: `documents` (metadata), `pages` (page store), and `chunks` (semantic chunks).
  - Handles hybrid retrieval (BM25 + HuggingFace dense embeddings) and RRF fusion.
  - Implements streaming LLM generation with automated token budgeting and fallback model failover on HTTP 429 rate limits.

- **`backend/database.py`**:
  - Manages MongoDB connections via `motor.motor_asyncio` (async) and `pymongo` (sync).
  - Enforces schema collections: `documents`, `pages`, `chunks`, `summaries`, `vector_store`, and `research_audits`.

---

## 3. Core Frontend Views & Components

- **`ResearchWorkspace.jsx`**:
  - Primary research interface.
  - Houses the document chip selector, research query textarea with `Cmd+Enter` shortcut, and grounded answer panel.
  - Renders claim verification cards with color-coded faithfulness badges.
  - Multi-tab inspector: Evidence Chunks, Retrieval & Evidence Trace, and Cross-Document Conflict Analysis.

- **`DocumentsView.jsx`**:
  - Document library with search, upload, and deletion capabilities.
  - Slide-out details drawer showing document metadata, Table of Contents, Page Store records, and Indexed Chunks.

- **`HistoryView.jsx`**:
  - Audit history table featuring query search and timestamping.
  - Responsive design: Converts from table to mobile cards on screens $\le 768\text{px}$.
  - One-click **Reopen** to restore full audit state via `GET /api/research/audit/{id}` without re-querying the LLM.
  - **Clear History** button with confirmation modal and destructive action guard.
  - JSON and Markdown audit export triggers.

- **`SettingsView.jsx`**:
  - System health monitor verifying API server, database connection, vector store, and LLM configuration.
  - Diagnostic tools including orphan cleanup and maintenance tasks.
