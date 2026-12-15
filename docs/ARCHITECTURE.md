# System Architecture & Technical Specifications

## 1. Architectural Overview

**VERIFIABLE RAG** transitions traditional generative Retrieval-Augmented Generation (RAG) into a research-grade, auditable document intelligence architecture. Standard RAG pipelines frequently suffer from ungrounded hallucinations, opaque retrieval ranking, unverified citation claims, and spurious conflict detection across multiple sources.

This architecture resolves those failure modes through a multi-tiered pipeline combining:
1. **Discrete Page Store & Ingestion**: Per-page document parsing, layout preservation, and granular chunk generation with strict page boundaries.
2. **Intent-Aware Hybrid Retrieval**: Combining lexical BM25 and dense semantic embeddings fused via Reciprocal Rank Fusion (RRF).
3. **Observable Evidence Tracing**: Transparent logging of candidate nodes, RRF ranking, score deltas, and context token budgets.
4. **Claim-Level Citation Verification**: Sentence-level decomposition of the LLM response, verifying that each atomic proposition is directly supported by verbatim text in the retrieved evidence chunks.
5. **Cross-Document Conflict Comparability Analysis**: Extraction of structured claims (subject, predicate, value, conditions) to detect genuine factual contradictions while rejecting non-comparable claims across differing contextual dimensions.
6. **Immutable Research Audit Persistence**: Self-contained research audit records stored in MongoDB, allowing full reconstruction of query, evidence, trace, claims, and conflicts without invoking LLM re-computation.

---

## 2. End-to-End Pipeline Data Flow

The following Mermaid sequence diagram illustrates the lifecycle of a research query:

```mermaid
flowchart TD
    subgraph Client["🖥️ User Workspace"]
        UQ["User Query & Document Selection"]
        Display["Grounded Answer + Claims + Evidence + Trace + Conflicts"]
    end

    subgraph ResearchEngine["⚡ Verifiable Research Engine"]
        IA["Intent Analysis & Token Budgeting"]
        RetRoute["Retrieval Route Selection"]
        
        subgraph HybridRetrieval["Hybrid Retrieval & Fusion"]
            BM25["Lexical Search (BM25)"]
            Dense["Dense Semantic Search (HuggingFace)"]
            RRF["Reciprocal Rank Fusion (k=60)"]
            EvidenceSelection["Evidence Selection (Top-K Chunks)"]
        end

        subgraph GenerationVerification["Audited Generation & Verification"]
            LLM["Grounded LLM Generation (Groq gpt-oss-120b)"]
            ClaimExt["Atomic Claim Extraction"]
            CiteVerif["Citation & Evidence Verification (Fuzzy Token Match)"]
            ConflictDet["Conflict Comparability Analysis (S-P-V Dimension Check)"]
        end

        AuditAssembler["Audit Record Assembler"]
    end

    subgraph DataTier["🗄️ Persistence & Storage"]
        DocStore[("MongoDB: documents")]
        PageStore[("MongoDB: pages")]
        ChunkStore[("MongoDB: chunks")]
        VecStore[("MongoDB: vector_store")]
        AuditStore[("MongoDB: research_audits")]
    end

    UQ --> IA
    IA --> RetRoute
    RetRoute --> BM25
    RetRoute --> Dense
    ChunkStore -.-> BM25
    VecStore -.-> Dense
    BM25 --> RRF
    Dense --> RRF
    RRF --> EvidenceSelection
    EvidenceSelection --> LLM
    LLM --> ClaimExt
    ClaimExt --> CiteVerif
    EvidenceSelection --> CiteVerif
    EvidenceSelection --> ConflictDet
    CiteVerif --> AuditAssembler
    ConflictDet --> AuditAssembler
    AuditAssembler --> AuditStore
    AuditAssembler --> Display
```

---

## 3. Document Ingestion & Storage Pipeline

The document ingestion pipeline processes source documents (PDFs, Markdown, text) through a deterministic 3-tier indexing hierarchy:

```mermaid
flowchart LR
    subgraph Ingestion["📥 Document Ingestion"]
        Upload["Document Upload (PDF)"]
        Parse["Page Extraction & OCR"]
        Summary["Page Summaries"]
        Chunking["Page-Aware Chunking"]
        Embed["Dense Vector Embedding"]
    end

    subgraph MultiTierStorage["🗄️ 3-Tier Storage Hierarchy"]
        DocRecord["Document Record\n(Tier 1: Metadata, Status, Hash)"]
        PageRecord["Discrete Page Store\n(Tier 2: Verbatim Text, Tables, TOC)"]
        ChunkRecord["Chunk & Vector Store\n(Tier 3: 384d Embeddings + BM25)"]
    end

    Upload --> Parse
    Parse --> DocRecord
    Parse --> PageRecord
    PageRecord --> Summary
    PageRecord --> Chunking
    Chunking --> Embed
    Embed --> ChunkRecord
```

### Storage Collections:
- **`documents`**: Top-level lifecycle records containing `filename`, `file_hash`, `file_size`, `total_pages`, `status` (`READY`, `PROCESSING`, `FAILED`), and processing stage milestones.
- **`pages`**: Discrete page repository preserving exact text content, extracted markdown tables, detected image references, and table-of-contents metadata.
- **`chunks`**: Text chunks preserving strict page boundaries, `chunk_number`, character offsets, and source document mapping.
- **`vector_store`**: 384-dimensional dense embeddings (`all-MiniLM-L6-v2`) mapped 1:1 to indexed chunks.
- **`research_audits`**: Complete research snapshots containing query, answer, claim verifications, evidence citations, retrieval traces, and conflict matrices.

---

## 4. Research Audit Schema & Relationships

Each research query generates an immutable audit record that can be reopened and exported without re-querying the language model:

```mermaid
classDiagram
    class ResearchAudit {
        +String audit_id
        +String query
        +String concise_grounded_answer
        +String evidence_status
        +DateTime created_at
        +AblationConfig ablation_config
    }

    class EvidenceChunk {
        +String chunk_id
        +String document_id
        +String document_name
        +Int page_number
        +String text
        +Float score
    }

    class ClaimVerification {
        +String claim_text
        +String verification_status
        +Float confidence_score
        +List~String~ matching_chunk_ids
        +List~Int~ cited_pages
    }

    class RetrievalTrace {
        +String trace_id
        +String query_intent
        +List~CandidateNode~ bm25_candidates
        +List~CandidateNode~ dense_candidates
        +List~CandidateNode~ rrf_ranked_candidates
        +Int context_tokens
        +VerificationSummary verification_result
    }

    class ConflictAnalysis {
        +Boolean has_conflicts
        +List~ConflictComparison~ comparisons
    }

    class ConflictComparison {
        +StructuredClaim claim_a
        +StructuredClaim claim_b
        +String status
        +List~String~ differing_dimensions
        +String explanation
    }

    ResearchAudit "1" *-- "many" EvidenceChunk : contains
    ResearchAudit "1" *-- "many" ClaimVerification : verifies
    ResearchAudit "1" *-- "1" RetrievalTrace : records
    ResearchAudit "1" *-- "1" ConflictAnalysis : evaluates
    ConflictAnalysis "1" *-- "many" ConflictComparison : lists
```

---

## 5. Component Subsystems

### 5.1 Query Intent & Dynamic Retrieval Router
The system classifies incoming queries into 10 distinct intent patterns:
1. **`MODE_PAGE`**: Direct queries targeting a specific page number (e.g., `"on page 8"`). Directly retrieves the page record from MongoDB `pages` collection.
2. **`MODE_TOC`**: Queries regarding document outline, structure, or index.
3. **`MODE_CHAPTER`**: Queries referencing chapter headings or sections.
4. **`MODE_TABLE`**: Queries targeting tabular data or numerical values.
5. **`MODE_IMAGE`**: Queries targeting figures, diagrams, or visual workflows.
6. **`MODE_COMPARE_PAGES`**: Cross-page comparison across two or more specific pages.
7. **`MODE_RANGE`**: Page range queries (e.g., `"pages 3 to 7"`).
8. **`MODE_BLANK_PAGES`**: Detection of scanned or unreadable pages.
9. **`MODE_DOCUMENT`**: High-level whole-document summarization.
10. **`MODE_SEMANTIC`**: General conceptual inquiries using hybrid BM25 + dense vector retrieval.

### 5.2 Reciprocal Rank Fusion (RRF)
For semantic retrieval, candidates from BM25 and dense vector search are merged using reciprocal rank scoring:
$$\text{RRF\_Score}(d) = \sum_{m \in \{\text{BM25}, \text{Dense}\}} \frac{1}{k + \text{rank}_m(d)}$$
where $k = 60$. This prevents dense scores from disproportionately dominating sparse exact keyword matches, guaranteeing that technical terms and proper nouns are surfaced alongside semantic paraphrases.

### 5.3 Claim-Level Verification Engine
The generated answer is segmented into atomic proposition sentences. Sentences conveying an absence of evidence (e.g., *"I couldn't find sufficient evidence..."*) are classified as meta-statements and excluded from factual claim extraction. Each factual claim is matched against retrieved evidence using token-set ratio scoring:
- **`SUPPORTED`**: Token match score $\ge 72\%$ against verbatim evidence with consistent semantic polarity.
- **`PARTIAL`**: Partial evidence match ($50\% - 71\%$).
- **`UNSUPPORTED`**: No corroborating evidence chunk found in retrieved context ($< 50\%$).

### 5.4 Structured Conflict Comparability Engine
Rather than relying on naive text cosine distance, the conflict detection engine breaks claims into structured components:
- **Subject**: Core entity or concept.
- **Predicate**: Operational relationship.
- **Value**: Stated property or outcome.
- **Conditions / Dimensions**: Temporal scope, operational mode (e.g., `forward` vs `reverse`), units, or versions.

Two claims are marked **`NOT_COMPARABLE`** if they evaluate distinct dimensions (e.g., forward diffusion adding noise vs. reverse diffusion removing noise). They are marked **`CONFIRMED_CONFLICT`** only if they share identical subjects, predicates, and conditions while asserting mutually contradictory values.
