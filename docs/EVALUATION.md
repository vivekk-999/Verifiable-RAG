# Evaluation Methodology & Verification Results

## 1. Evaluation Methodology

The Verifiable RAG pipeline was evaluated against empirical test queries using canonical research documents:
1. `Context Engineering.pdf` (21 pages, 22 chunks, READY)
2. `Diffusion Models.pdf` (24 pages, 24 chunks, READY)

The evaluation focuses on three core verification capabilities:
1. **Factual Grounding & Citation Correctness**: Ensuring generated statements are supported by verbatim text and accurate page citations.
2. **Insufficient Evidence Semantics**: Ensuring queries about topics absent from indexed documents trigger an explicit `INSUFFICIENT_EVIDENCE` state rather than hallucinated factual claims.
3. **Conflict Detection Precision**: Ensuring cross-document conflict detection correctly distinguishes between genuine factual contradictions and statements that evaluate differing contextual dimensions (`NOT_COMPARABLE`).

---

## 2. Real Query Evaluation Suite & Observed Results

The following test suite was executed against the application with full claim-level verification (supporting live cloud generation via Groq and local execution via Ollama `qwen3:8b` as utilized in the research evaluation benchmark):

| # | Query | Targeted Document(s) | Observed Evidence Status | Extracted Claims | Retrieved Chunks | Confirmed Conflicts | Result |
|---|---|---|---|---|---|---|---|
| 1 | **What is Context Engineering?** | `Context Engineering.pdf` | `SUPPORTED` | 8 | 8 | 0 | **PASS** |
| 2 | **How does forward diffusion differ from reverse diffusion?** | `Diffusion Models.pdf` | `SUPPORTED` | 2 | 8 | 0 | **PASS** |
| 3 | **What is CLIP and what is its role?** | `Diffusion Models.pdf` | `SUPPORTED` | 15 | 8 | 0 | **PASS** |
| 4 | **What is Kubernetes?** | `Context Engineering.pdf`, `Diffusion Models.pdf` | `INSUFFICIENT_EVIDENCE` | 0 | 8 | 0 | **PASS** |

---

## 3. Query-by-Query Analysis

### Query 1: "What is Context Engineering?"
- **Context Grounding**: The query retrieved chunks from `Context Engineering.pdf` (Pages 3, 5, 8, 15).
- **Generated Answer**: Defined Context Engineering as the structured practice of providing language models with instructions, context, and operational parameters.
- **Citation Assignment**: Exact citations rendered: `[Document: Context Engineering.pdf, Page 5]`.
- **Claim Verification**: 8 atomic claims extracted. All 8 verified with confidence scores $\ge 0.82$, resulting in a Faithfulness Score of **1.0**.

### Query 2: "How does forward diffusion differ from reverse diffusion?"
- **Context Grounding**: Retrieved chunks from `Diffusion Models.pdf` describing the forward noising process and the reverse denoising process (Pages 4, 8, 9, 12).
- **Generated Answer**: Outlined forward diffusion as adding Gaussian noise iteratively until pure noise is obtained, versus reverse diffusion training a neural network to reconstruct the original data distribution.
- **Conflict Comparability Handling**:
  - *Previous False-Positive Risk*: Naive keyword matching previously marked forward vs. reverse descriptions as a conflict because one statement describes noise addition while the other describes noise removal.
  - *Observed Correct Behavior*: The structured comparability engine detected differing operational dimensions (`conditions: ['forward', 'reverse']`), correctly classifying them as `NOT_COMPARABLE`. Confirmed conflicts remained **0**.

### Query 3: "What is CLIP and what is its role?"
- **Context Grounding**: Retrieved chunks from `Diffusion Models.pdf` (Pages 16, 17, 18) discussing text-to-image conditioning.
- **Generated Answer**: Clarified CLIP (Contrastive Language-Image Pre-Training) as a dual text-image encoder that provides semantic text embeddings to guide the diffusion UNet.
- **Citation Assignment**: Citations to Pages 16 and 17 correctly rendered and verified against source text.
- **Claim Verification**: 15 claims extracted, all verified as `SUPPORTED`.

### Query 4: "What is Kubernetes?" (Out-of-Domain / Insufficient Evidence)
- **Context Grounding**: Kubernetes is not discussed in either `Context Engineering.pdf` or `Diffusion Models.pdf`.
- **Generated Answer**: *"I couldn't find sufficient evidence in the retrieved context to answer this question."*
- **Evidence Status**: Classified as `INSUFFICIENT_EVIDENCE`.
- **UI Rendering**: The research workspace rendered the `.insufficient-evidence-card` banner alerting the user that the indexed corpus does not contain corroborating evidence.
- **Claim Extraction Guard**: Zero factual claims were extracted from the absence statement, ensuring the uncorroborated topic did not register as supported factual assertions.

---

## 4. Distinguishing SUPPORTED from INSUFFICIENT_EVIDENCE

A critical failure mode in traditional RAG is treating negative or meta-statements as verified factual claims. For example:
> *"The retrieved context does not mention Kubernetes."*

If naively parsed, an RAG system might extract:
- Claim: *"Kubernetes is not mentioned."*
- Corroborating text: Not found.
- Status: `UNSUPPORTED`.

This paradoxically causes an honest acknowledgment of absence to register as an ungrounded hallucination or failed audit.

### Architectural Solution Implemented:
1. **Absence Assertion Normalization**: Overconfident document-wide absence statements (e.g., *"The document does not describe X at all"*) are normalized to conservative scope statements (*"No relevant discussion of X was found in the retrieved evidence"*).
2. **Regex Pattern Matching**: Incoming answers matching `INSUFFICIENT_EVIDENCE_PATTERNS` are flagged immediately as `INSUFFICIENT_EVIDENCE`.
3. **Exclusion of Meta-Statements from Claims**: Sentences articulating an absence of information are filtered out during atomic claim extraction. Consequently, `total_claims = 0` and `evidence_status = "INSUFFICIENT_EVIDENCE"`, presenting a clean, unambiguous state to the researcher.

---

## 5. Conflict Detection Evaluation & Comparability Rules

The conflict detection engine evaluates candidate claim pairs across indexed evidence chunks.

### Observed Behaviors:

#### 1. Preventing False-Positive Conflicts (`NOT_COMPARABLE`)
In multi-page or multi-document corpora, different pages frequently discuss different facets of an entity:
- **Example A**: `Context Engineering.pdf`, Page 5 defines a prompt as *"just one component of a complete context engineering system"*.
- **Example B**: `Context Engineering.pdf`, Page 8 defines LangChain's role as *"chaining language models with multiple tools"*.
- **Evaluation**: The conflict detector extracts differing subjects (`A prompt` vs `The power of LangChain`) and differing condition modifiers (`with context` vs `with multiple tools`).
- **Result**: Categorized as `NOT_COMPARABLE` with reason:
  `"Statements evaluate distinct contextual dimensions (with multiple vs with context)."`
  No false conflict is raised.

#### 2. Dimensional Modifiers
The system maintains a domain taxonomy of distinguishing modifiers:
- `forward` vs `reverse`
- `training` vs `inference`
- `minimum` vs `maximum`
- `input` vs `output`
- `encoder` vs `decoder`
- `local` vs `global`
- `dense` vs `sparse`

When two statements share identical subjects and predicates but differ in distinguishing modifiers, they are classified as complementary aspects (`NOT_COMPARABLE`) rather than conflicting facts.

#### 3. Confirmed Conflict Semantics (`CONFIRMED_CONFLICT`)
A genuine conflict is confirmed only when:
1. Normalized subjects match ($\ge 75\%$ token sort similarity).
2. Normalized predicates represent the same relation ($\ge 70\%$ string ratio or exact match).
3. Dimensional conditions and temporal versions match.
4. Extracted values or assertions are mutually exclusive (e.g., numerical discrepancy or opposing polarity).
