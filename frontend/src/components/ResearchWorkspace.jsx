import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import {
    Search,
    FileText,
    CheckCircle2,
    AlertTriangle,
    AlertCircle,
    Sliders,
    Download,
    Layers,
    ShieldCheck,
    Scale,
    ArrowUpRight,
    Info,
    RefreshCw,
    BookOpen,
    Eye,
    Plus,
    X,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import PdfViewerModal from './PdfViewerModal';
import {
    executeResearchQuery,
    exportResearchAudit,
    fetchResearchAudit,
} from '../api';


const BENCHMARK_QUERIES = [
    { label: "Chapter 6 Identification", query: "What is Chapter 6 of A_Course_in_Python.pdf? Give the exact title and starting page." },
    { label: "Page 103 Specific Lookup", query: "What is on page 103 of A_Course_in_Python.pdf?" },
    { label: "Page 183 Sympy Integration", query: "What mathematical operation and function is demonstrated on page 183?" },
    { label: "Compare Page 26 & 56", query: "Compare the topics covered on page 26 and page 56 of A_Course_in_Python.pdf." },
    { label: "Unsupported Claim Verification", query: "Explain quantum chromodynamics and superconducting qubits according to this Python textbook." },
    { label: "Cross-Doc Conflict Test", query: "What is the maximum latency of the distributed storage engine under standard workload?" }
];

const EXECUTION_STAGES = [
    "Analyzing query intent & route...",
    "Retrieving candidate passages (BM25 + Dense)...",
    "Computing Reciprocal Rank Fusion & token budget...",
    "Generating grounded answer & extracting claims...",
    "Verifying citations & detecting cross-document conflicts..."
];

export default function ResearchWorkspace({
    files = [],
    onOpenUpload,
    showToast
}) {
    // ─── Document Selection State ────────────────────────────────────────────
    // Files arrive asynchronously. Starting with an empty scope prevents a stale,
    // hard-coded filename from being sent to retrieval before the corpus has loaded.
    const [selectedDocs, setSelectedDocs] = useState([]);

    // ─── Query & Execution State ─────────────────────────────────────────────
    const [query, setQuery] = useState("What are the key findings in the selected document? Cite the relevant source pages.");
    const [isLoading, setIsLoading] = useState(false);
    const [loadingStageIndex, setLoadingStageIndex] = useState(0);
    const [errorMessage, setErrorMessage] = useState(null);

    // ─── Auditable Research Result ───────────────────────────────────────────
    const [auditableAnswer, setAuditableAnswer] = useState(null);
    const [activeTab, setActiveTab] = useState('evidence'); // 'evidence' | 'trace' | 'conflicts'

    // ─── PDF Viewer Modal State ──────────────────────────────────────────────
    const [pdfModalOpen, setPdfModalOpen] = useState(false);
    const [pdfViewerDoc, setPdfViewerDoc] = useState('');
    const [pdfViewerPage, setPdfViewerPage] = useState(1);
    const [pdfViewerPassage, setPdfViewerPassage] = useState('');

    // ─── Ablation Experiment Configuration ───────────────────────────────────
    const [showAblationModal, setShowAblationModal] = useState(false);
    const [ablationConfig, setAblationConfig] = useState({
        page_aware_retrieval: true,
        toc_routing: true,
        hybrid_retrieval: true,
        citation_verification: true,
        conflict_detection: true,
        evidence_tracing: true
    });

    const location = useLocation();
    const textareaRef = useRef(null);

    // Restore existing audit record if reopened from History
    useEffect(() => {
        if (location.state?.auditRecord) {
            const rec = location.state.auditRecord;
            setAuditableAnswer(rec);
            setQuery(rec.query || '');
            const docs = rec.trace?.documents_searched?.length > 0
                ? rec.trace.documents_searched
                : (Array.isArray(rec.documents) && rec.documents.length > 0 ? rec.documents : null);
            if (docs) {
                setSelectedDocs(docs);
            }
        } else if (location.state?.auditId) {
            fetchResearchAudit(location.state.auditId)
                .then(data => {
                    if (data) {
                        setAuditableAnswer(data);
                        setQuery(data.query || '');
                        const docs = data.trace?.documents_searched?.length > 0
                            ? data.trace.documents_searched
                            : (Array.isArray(data.documents) && data.documents.length > 0 ? data.documents : null);
                        if (docs) {
                            setSelectedDocs(docs);
                        }
                    }
                })
                .catch(err => console.error('Failed to restore audit record:', err));
        } else if (location.state?.selectedDoc) {
            setSelectedDocs([location.state.selectedDoc]);
        }
    }, [location.state]);

    // Sync selection after async corpus loading, and repair a scope whose document
    // is no longer present. This ensures the submitted document name always maps
    // to an indexed document on the backend.
    useEffect(() => {
        if (files.length === 0) return;
        const availableNames = new Set(files.map((file) => file.filename || file.name).filter(Boolean));
        setSelectedDocs((current) => {
            const availableSelection = current.filter((name) => availableNames.has(name));
            return availableSelection.length > 0
                ? availableSelection
                : (current.length > 0 && current[0] ? current : [files[0].filename || files[0].name]);
        });
    }, [files]);

    // Indeterminate Stage Progress Simulator
    useEffect(() => {
        if (!isLoading) {
            setLoadingStageIndex(0);
            return;
        }
        const interval = setInterval(() => {
            setLoadingStageIndex(prev => (prev + 1) % EXECUTION_STAGES.length);
        }, 1600);
        return () => clearInterval(interval);
    }, [isLoading]);

    // ─── Document Selection Handlers ─────────────────────────────────────────
    const handleDocToggle = (docName) => {
        if (selectedDocs.includes(docName)) {
            if (selectedDocs.length > 1) {
                setSelectedDocs(selectedDocs.filter(d => d !== docName));
            } else {
                showToast?.("At least one document must remain selected", "info");
            }
        } else {
            setSelectedDocs([...selectedDocs, docName]);
        }
    };

    const handleSelectAllDocs = () => {
        if (files.length > 0) {
            setSelectedDocs(files.map(f => f.filename || f.name));
        }
    };

    const handleClearSelection = () => {
        if (files.length > 0) {
            setSelectedDocs([files[0].filename || files[0].name]);
        }
    };

    const handleAblationToggle = (key) => {
        setAblationConfig(prev => ({
            ...prev,
            [key]: !prev[key]
        }));
    };

    // ─── Query Submission ────────────────────────────────────────────────────
    const handleRunQuery = async (customQuery = null) => {
        const queryText = (customQuery || query || '').trim();
        if (!queryText) {
            showToast?.("Please enter a research question", "error");
            return;
        }

        if (files.length === 0 && selectedDocs.length === 0) {
            showToast?.("No documents available to query. Please upload a document first.", "warning");
            return;
        }

        setIsLoading(true);
        setErrorMessage(null);

        try {
            const result = await executeResearchQuery({
                query: queryText,
                documentNames: selectedDocs,
                ablationConfig: ablationConfig,
                responseMode: 'balanced'
            });

            setAuditableAnswer(result);

            if (result.conflicts?.has_conflicts) {
                showToast?.(result.conflicts.summary_warning || "Cross-document conflict detected", "warning");
            } else {
                showToast?.("Grounded answer with verified evidence generated", "success");
            }
        } catch (err) {
            console.error("Research query execution failed:", err);
            const msg = err.message || "Failed to execute research query";
            setErrorMessage(msg);
            showToast?.(msg, "error");
        } finally {
            setIsLoading(false);
        }
    };

    // ─── PDF Navigation ──────────────────────────────────────────────────────
    const handleOpenPdfPage = (docName, pageNum, passage = '') => {
        const targetDoc = docName || selectedDocs[0] || (files[0]?.filename) || 'A_Course_in_Python.pdf';
        const targetPage = parseInt(pageNum, 10) || 1;
        setPdfViewerDoc(targetDoc);
        setPdfViewerPage(targetPage);
        setPdfViewerPassage(passage);
        setPdfModalOpen(true);
    };

    // ─── Audit Export ────────────────────────────────────────────────────────
    const handleExportAudit = async (format = 'json') => {
        if (!auditableAnswer?.audit_id) {
            showToast?.("No audit record available to export", "error");
            return;
        }
        try {
            const data = await exportResearchAudit(auditableAnswer.audit_id, format);
            let blob;
            let filename;
            if (format === 'markdown') {
                blob = new Blob([data], { type: 'text/markdown;charset=utf-8' });
                filename = `audit_${auditableAnswer.audit_id}.md`;
            } else {
                blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
                filename = `audit_${auditableAnswer.audit_id}.json`;
            }
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast?.(`Audit record exported as ${format.toUpperCase()}`, "success");
        } catch (err) {
            showToast?.(`Export failed: ${err.message}`, "error");
        }
    };

    // ─── Derived Telemetry ───────────────────────────────────────────────────
    const telemetry = useMemo(() => {
        if (!auditableAnswer) return null;
        const evidenceStatus = auditableAnswer.evidence_status || 'SUPPORTED';
        const totalClaims = auditableAnswer.claims?.length || 0;
        const verifiedClaims = auditableAnswer.claims?.filter(c => c.status === 'SUPPORTED').length || 0;
        const unsupportedClaims = auditableAnswer.claims?.filter(c => c.status === 'UNSUPPORTED').length || 0;
        const route = auditableAnswer.trace?.selected_retrieval_route || 'hybrid_rrf';
        const evidenceCount = auditableAnswer.evidence?.length || 0;
        const docsSearched = auditableAnswer.trace?.documents_searched || selectedDocs;
        const createdAt = auditableAnswer.created_at ? new Date(auditableAnswer.created_at).toLocaleTimeString() : null;

        return {
            evidenceStatus,
            totalClaims,
            verifiedClaims,
            unsupportedClaims,
            route,
            evidenceCount,
            docsSearched,
            createdAt
        };
    }, [auditableAnswer, selectedDocs]);

    // ─── Render Interactive Markdown Citations ───────────────────────────────
    const renderMarkdownContent = (content) => {
        if (!content) return null;

        // Custom citation button parser supporting [Doc, p. X], [p. X], [1], and [Document: Doc, Page X]
        const processTextNode = (text) => {
            const regex = /\[(?:(?:Document:\s*)?([^,\]]+),\s*)?(?:p\.|page)?[\s\u2000-\u200B\u202F]*(\d+)(?:-\d+)?\]/gi;
            const parts = [];
            let lastIndex = 0;
            let match;

            while ((match = regex.exec(text)) !== null) {
                if (match.index > lastIndex) {
                    parts.push(text.substring(lastIndex, match.index));
                }

                const rawDoc = match[1] ? match[1].replace(/^Document:\s*/i, '').trim() : null;
                const num = parseInt(match[2], 10);
                const fullCitation = match[0];
                const isExplicitPage = /p\.|page/i.test(fullCitation) || (rawDoc !== null);

                let targetDoc = rawDoc || selectedDocs[0] || files[0]?.filename || 'A_Course_in_Python.pdf';
                let targetPage = num;
                let targetPassage = '';

                if (!isExplicitPage && auditableAnswer?.claims && num <= auditableAnswer.claims.length) {
                    // Numbered reference matching claim: [1], [2]
                    const matchedClaim = auditableAnswer.claims[num - 1];
                    if (matchedClaim?.page_number) {
                        targetDoc = matchedClaim.document_name || targetDoc;
                        targetPage = matchedClaim.page_number;
                        targetPassage = matchedClaim.exact_supporting_passage || '';
                    }
                } else if (!isExplicitPage && auditableAnswer?.evidence && num <= auditableAnswer.evidence.length && num < 10) {
                    // Numbered reference matching evidence chunk: [1], [2]
                    const matchedEv = auditableAnswer.evidence[num - 1];
                    if (matchedEv?.page_number) {
                        targetDoc = matchedEv.document_name || targetDoc;
                        targetPage = matchedEv.page_number;
                        targetPassage = matchedEv.source_text || '';
                    }
                } else {
                    // Direct page citation e.g. [p. 161] or [Document: A_Course_in_Python.pdf, Page 161]
                    const matchedEv = auditableAnswer?.evidence?.find(e => e.page_number === targetPage);
                    if (matchedEv) {
                        targetPassage = matchedEv.source_text || '';
                    }
                }

                parts.push(
                    <button
                        key={`${match.index}-${targetPage}`}
                        type="button"
                        className="interactive-citation-badge"
                        onClick={() => handleOpenPdfPage(targetDoc, targetPage, targetPassage)}
                        title={`Click to open ${targetDoc} at Page ${targetPage}`}
                    >
                        {fullCitation}
                    </button>
                );
                lastIndex = regex.lastIndex;
            }

            if (lastIndex < text.length) {
                parts.push(text.substring(lastIndex));
            }

            return parts.length > 0 ? parts : text;
        };

        return (
            <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                    p: ({ node, children, ...props }) => {
                        const newChildren = React.Children.map(children, child => {
                            if (typeof child === 'string') {
                                return processTextNode(child);
                            }
                            return child;
                        });
                        return <p {...props}>{newChildren}</p>;
                    },
                    li: ({ node, children, ...props }) => {
                        const newChildren = React.Children.map(children, child => {
                            if (typeof child === 'string') {
                                return processTextNode(child);
                            }
                            return child;
                        });
                        return <li {...props}>{newChildren}</li>;
                    }
                }}
            >
                {content}
            </ReactMarkdown>
        );
    };

    return (
        <div className="research-workbench">
            {/* ── LEFT / CENTER MAIN COLUMN: QUERY, TELEMETRY, ANSWER, CLAIMS ── */}
            <div className="research-center-col">
                {/* ── 1. RESEARCH HEADER ── */}
                <header className="research-page-header">
                    <div className="header-title-block">
                        <div className="research-pill-tag">
                            <Scale size={13} className="text-accent" />
                            <span>PAGE-AWARE EVIDENCE WORKBENCH</span>
                        </div>
                        <h1 className="research-heading">Research</h1>
                        <p className="research-tagline">
                            Ask a question across your indexed documents.
                        </p>
                    </div>

                    <div className="header-action-block">
                        <button
                            type="button"
                            className={`btn-secondary ${showAblationModal ? 'btn-active' : ''}`}
                            onClick={() => setShowAblationModal(!showAblationModal)}
                            title="Toggle experimental ablation switches"
                        >
                            <Sliders size={14} />
                            <span>Ablation Controls</span>
                        </button>

                        {auditableAnswer && (
                            <div className="audit-export-btns">
                                <button
                                    type="button"
                                    className="btn-secondary"
                                    onClick={() => handleExportAudit('markdown')}
                                    title="Export complete audit dossier as Markdown"
                                >
                                    <Download size={14} />
                                    <span>Export MD</span>
                                </button>
                                <button
                                    type="button"
                                    className="btn-secondary"
                                    onClick={() => handleExportAudit('json')}
                                    title="Export structured audit dossier as JSON"
                                >
                                    <FileText size={14} />
                                    <span>Export JSON</span>
                                </button>
                            </div>
                        )}
                    </div>
                </header>

                {/* ── ABLATION CONTROLS DRAWER ── */}
                {showAblationModal && (
                    <div className="ablation-controls-panel">
                        <div className="ablation-panel-header">
                            <div className="ablation-panel-title">
                                <strong>Reproducible Ablation Switches</strong>
                                <span>Isolate individual pipeline mechanisms to measure empirical impact:</span>
                            </div>
                            <button
                                type="button"
                                className="btn-icon"
                                onClick={() => setShowAblationModal(false)}
                                aria-label="Close ablation panel"
                            >
                                <X size={15} />
                            </button>
                        </div>
                        <div className="ablation-switches-grid">
                            {[
                                { key: 'page_aware_retrieval', label: 'Page-Aware Retrieval', desc: 'Preserves strict page boundaries & Page Store lookups' },
                                { key: 'toc_routing', label: 'TOC / Chapter Routing', desc: 'Navigates formal outline & chapter spans' },
                                { key: 'hybrid_retrieval', label: 'BM25 + Dense RRF Hybrid', desc: 'Reciprocal Rank Fusion (k=60)' },
                                { key: 'citation_verification', label: 'Claim-Level Citation Verification', desc: 'Exact passage grounding & unsupported claim flagging' },
                                { key: 'conflict_detection', label: 'Cross-Doc Conflict Detection', desc: 'Multi-dimensional claim comparison pipeline' },
                                { key: 'evidence_tracing', label: 'Observable Evidence Tracing', desc: 'Intermediate candidate scores & rankings' }
                            ].map(({ key, label, desc }) => (
                                <label key={key} className={`ablation-toggle-box ${ablationConfig[key] ? 'is-active' : 'is-inactive'}`}>
                                    <input
                                        type="checkbox"
                                        checked={ablationConfig[key]}
                                        onChange={() => handleAblationToggle(key)}
                                    />
                                    <div className="ablation-toggle-content">
                                        <span className="ablation-item-name">{label}</span>
                                        <span className="ablation-item-desc">{desc}</span>
                                    </div>
                                </label>
                            ))}
                        </div>
                    </div>
                )}

                {/* ── 2. DOCUMENT SELECTOR ── */}
                <div className="doc-selector-container">
                    <div className="doc-selector-header">
                        <div className="doc-selector-title-group">
                            <span className="doc-selector-title">Document selection</span>
                            <span className="doc-count-badge">
                                {selectedDocs.length} of {files.length} selected
                            </span>
                        </div>
                        {files.length > 0 && (
                            <div className="doc-quick-actions">
                                <button
                                    type="button"
                                    className="btn-link"
                                    onClick={handleSelectAllDocs}
                                    title="Select all indexed documents"
                                >
                                    Select All ({files.length})
                                </button>
                                <span className="action-sep">•</span>
                                <button
                                    type="button"
                                    className="btn-link"
                                    onClick={handleClearSelection}
                                    title="Restore the default document selection"
                                >
                                    Reset selection
                                </button>
                                {onOpenUpload && (
                                    <>
                                        <span className="action-sep">•</span>
                                        <button
                                            type="button"
                                            className="btn-link text-accent"
                                            onClick={onOpenUpload}
                                            title="Upload another document"
                                        >
                                            + Add Document
                                        </button>
                                    </>
                                )}
                            </div>
                        )}
                    </div>

                    {files.length === 0 ? (
                        <div className="no-docs-alert">
                            <Info size={16} className="text-secondary" />
                            <div className="no-docs-text">
                                <strong>No indexed documents</strong>
                                <p>Upload a document to begin research.</p>
                            </div>
                            {onOpenUpload && (
                                <button
                                    type="button"
                                    className="btn-primary btn-sm"
                                    onClick={onOpenUpload}
                                >
                                    <Plus size={13} /> Upload Document
                                </button>
                            )}
                        </div>
                    ) : (
                        <div className="doc-chips-wrap">
                            {files.map((f, i) => {
                                const name = f.filename || f.name || `Document_${i + 1}`;
                                const isSelected = selectedDocs.includes(name);
                                return (
                                    <button
                                        key={name}
                                        type="button"
                                        className={`doc-chip-btn ${isSelected ? 'selected' : ''}`}
                                        onClick={() => handleDocToggle(name)}
                                        title={isSelected ? `Remove ${name} from query scope` : `Add ${name} to query scope`}
                                    >
                                        <FileText size={13} className="doc-chip-icon" />
                                        <span className="doc-chip-name">{name}</span>
                                        {isSelected ? (
                                            <span className="doc-chip-check">✓</span>
                                        ) : (
                                            <span className="doc-chip-add">+</span>
                                        )}
                                    </button>
                                );
                            })}
                            {onOpenUpload && (
                                <button
                                    type="button"
                                    className="doc-chip-btn add-new-doc-chip"
                                    onClick={onOpenUpload}
                                    title="Upload and index a new document"
                                >
                                    <Plus size={13} />
                                    <span>Add Document</span>
                                </button>
                            )}
                        </div>
                    )}

                    {files.length > 0 && selectedDocs.length === 0 && (
                        <div className="doc-selector-warning">
                            <AlertTriangle size={13} />
                            <span>Select at least one document above to run research queries.</span>
                        </div>
                    )}
                </div>

                {/* ── 3. QUERY INPUT COMPOSER ── */}
                <div className="query-composer-card">
                    <div className="query-input-row">
                        <div className="query-icon-cell">
                            <Search size={18} className="query-search-icon" />
                        </div>
                        <textarea
                            ref={textareaRef}
                            className="research-textarea"
                            rows={2}
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                            placeholder="Ask a question about your indexed documents..."
                            disabled={isLoading}
                            onKeyDown={(e) => {
                                if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                                    e.preventDefault();
                                    handleRunQuery();
                                }
                            }}
                        />
                        <button
                            type="button"
                            className="btn-primary run-query-btn"
                            onClick={() => handleRunQuery()}
                            disabled={isLoading || !query.trim() || selectedDocs.length === 0}
                            title="Submit question (Cmd/Ctrl + Enter)"
                        >
                            {isLoading ? (
                                <>
                                    <RefreshCw size={14} className="animate-spin" />
                                    <span>Running...</span>
                                </>
                            ) : (
                                <>
                                    <span>Run Research</span>
                                    <ArrowUpRight size={14} />
                                </>
                            )}
                        </button>
                    </div>

                    <div className="composer-footer-row">
                        <span className="shortcut-hint">
                            <span>Research query</span>
                            <span className="shortcut-keys">Press <kbd>⌘</kbd> <kbd>Enter</kbd> to run</span>
                        </span>

                        {/* Benchmark Test Presets */}
                        <div className="benchmark-presets">
                            <span className="presets-label">Try a prompt</span>
                            <div className="preset-buttons-list">
                                {BENCHMARK_QUERIES.map((sq, idx) => (
                                    <button
                                        key={idx}
                                        type="button"
                                        className="preset-tag-btn"
                                        onClick={() => {
                                            setQuery(sq.query);
                                            handleRunQuery(sq.query);
                                        }}
                                        disabled={isLoading}
                                    >
                                        {sq.label}
                                    </button>
                                ))}
                            </div>
                        </div>
                    </div>
                </div>

                {/* ── 4. EXECUTION STATE / LOADING BANNER ── */}
                {isLoading && (
                    <div className="query-progress-card" role="status" aria-live="polite">
                        <div className="progress-spinner-box">
                            <RefreshCw size={20} className="animate-spin text-accent" />
                        </div>
                        <div className="progress-text-block">
                            <span className="progress-stage-title">Executing Verifiable RAG Pipeline</span>
                            <span className="progress-stage-subtitle">
                                {EXECUTION_STAGES[loadingStageIndex]}
                            </span>
                        </div>
                    </div>
                )}

                {/* ── 5. ERROR STATE (IF FAILED) ── */}
                {errorMessage && (
                    <div className="query-error-card" role="alert">
                        <AlertCircle size={20} className="text-danger" />
                        <div className="error-text-block">
                            <strong className="error-title">Research Query Failed</strong>
                            <p className="error-desc">{errorMessage}</p>
                        </div>
                        <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => handleRunQuery()}
                        >
                            <RefreshCw size={13} /> Retry
                        </button>
                    </div>
                )}

                {/* ── 6. FACTUAL TELEMETRY STRIP ── */}
                {telemetry && !isLoading && (
                    <div className="research-telemetry-bar">
                        <div className="telemetry-pill">
                            <span className="tel-label">Route:</span>
                            <span className="tel-value route-code">{telemetry.route}</span>
                        </div>
                        <div className="telemetry-pill">
                            <span className="tel-label">Searched:</span>
                            <span className="tel-value">{telemetry.docsSearched.length} doc(s)</span>
                        </div>
                        <div className="telemetry-pill">
                            <span className="tel-label">Evidence:</span>
                            <span className="tel-value">{telemetry.evidenceCount} chunk(s)</span>
                        </div>
                        <div className="telemetry-pill">
                            <span className="tel-label">Verification:</span>
                            {telemetry.evidenceStatus === 'INSUFFICIENT_EVIDENCE' || telemetry.totalClaims === 0 ? (
                                <span className="tel-value text-amber">
                                    Insufficient Evidence (0 claims)
                                </span>
                            ) : (
                                <span className={`tel-value ${telemetry.unsupportedClaims === 0 ? 'text-success' : 'text-warning'}`}>
                                    {telemetry.verifiedClaims}/{telemetry.totalClaims} Claims Verified
                                </span>
                            )}
                        </div>
                        {telemetry.createdAt && (
                            <div className="telemetry-pill">
                                <span className="tel-label">Timestamp:</span>
                                <span className="tel-value">{telemetry.createdAt}</span>
                            </div>
                        )}
                    </div>
                )}

                {/* ── 7. CONFLICT WARNING BANNER (CONDITIONAL) ── */}
                {auditableAnswer?.conflicts?.has_conflicts && !isLoading && (
                    <div className="conflict-alert-banner">
                        <div className="conflict-alert-icon">
                            <AlertTriangle size={18} />
                        </div>
                        <div className="conflict-alert-text">
                            <h4 className="conflict-alert-title">Cross-Document Conflict Detected</h4>
                            <p className="conflict-alert-desc">
                                {auditableAnswer.conflicts.summary_warning ||
                                    `${auditableAnswer.conflicts.confirmed_conflicts.length} statement(s) require review across sources.`}
                            </p>
                        </div>
                        <button
                            type="button"
                            className="conflict-review-btn"
                            onClick={() => setActiveTab('conflicts')}
                        >
                            Review Conflicts ({auditableAnswer.conflicts.confirmed_conflicts.length})
                        </button>
                    </div>
                )}

                {/* ── 8. CENTRAL GROUNDED ANSWER PANEL ── */}
                <div className="grounded-answer-panel">
                    <div className="answer-panel-header">
                        <div className="answer-header-title">
                            <ShieldCheck size={18} className="text-accent" />
                            <h2>Grounded Answer</h2>
                        </div>
                        {auditableAnswer && (
                            <div className="answer-audit-meta">
                                {auditableAnswer.evidence_status === 'INSUFFICIENT_EVIDENCE' && (
                                    <span className="status-pill-insufficient">
                                        Insufficient Evidence
                                    </span>
                                )}
                                <span className="audit-id-badge">
                                    Audit ID: <code>{auditableAnswer.audit_id}</code>
                                </span>
                            </div>
                        )}
                    </div>

                    {!auditableAnswer && !isLoading && (
                        <div className="research-empty-placeholder">
                            <BookOpen size={36} className="empty-icon-subtle" />
                            <h3>Research your indexed documents</h3>
                            <p>
                                Ask a question and the system will show:
                            </p>
                            <ul className="empty-features-list">
                                <li><strong>Grounded answer</strong> with strict verifiable assertions</li>
                                <li><strong>Exact source pages</strong> deep-linked to the PDF viewer</li>
                                <li><strong>Evidence</strong> retrieved via BM25 + Dense RRF</li>
                                <li><strong>Retrieval &amp; Evidence Trace</strong> detailing pipeline operations</li>
                                <li><strong>Claim Verification</strong> flagging ungrounded assertions</li>
                                <li><strong>Conflicts</strong> across multiple sources</li>
                            </ul>
                        </div>
                    )}

                    {auditableAnswer && (
                        <div className="answer-body-container">
                            {/* Insufficient Evidence Notice */}
                            {auditableAnswer.evidence_status === 'INSUFFICIENT_EVIDENCE' && (
                                <div className="insufficient-evidence-alert-card" style={{
                                    display: 'flex',
                                    flexDirection: 'column',
                                    gap: '6px',
                                    padding: '16px 20px',
                                    marginBottom: '16px',
                                    borderRadius: '8px',
                                    backgroundColor: 'rgba(234, 179, 8, 0.08)',
                                    border: '1px solid rgba(234, 179, 8, 0.3)'
                                }}>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                        <AlertTriangle size={15} style={{ color: '#eab308' }} />
                                        <strong style={{ fontSize: '12px', letterSpacing: '0.06em', color: '#eab308', textTransform: 'uppercase' }}>
                                            INSUFFICIENT EVIDENCE
                                        </strong>
                                    </div>
                                    <p style={{ margin: 0, fontSize: '14px', color: '#f1f5f9', fontStyle: 'italic' }}>
                                        "I couldn't find sufficient evidence in the indexed documents to answer this question."
                                    </p>
                                </div>
                            )}

                            {/* Grounded Prose Text */}
                            <div className="answer-prose-content">
                                {renderMarkdownContent(auditableAnswer.concise_grounded_answer)}
                            </div>

                            {/* ── 9. CLAIM VERIFICATION BREAKDOWN ── */}
                            <div className="claim-verification-section">
                                <div className="claim-section-header">
                                    <CheckCircle2 size={16} className="text-accent" />
                                    <h3>Claim Verification</h3>
                                </div>
                                <p className="claim-section-desc">
                                    Every factual assertion extracted from the answer is cross-checked against verbatim evidence chunks:
                                </p>

                                {auditableAnswer.evidence_status === 'INSUFFICIENT_EVIDENCE' || !auditableAnswer.claims?.length ? (
                                    <div className="claim-audit-card insufficient-evidence-card">
                                        <div className="claim-card-top-row">
                                            <span className="claim-status-pill pill-unsupported">
                                                <Info size={12} />
                                                <span>[INSUFFICIENT EVIDENCE]</span>
                                            </span>
                                        </div>
                                        <div className="claim-assertion-text">
                                            No factual document claims requiring citation verification.
                                        </div>
                                        <div className="claim-unverified-warning text-secondary">
                                            The retrieved document chunks contain insufficient evidence to answer this query. The response conservatively reports the absence of evidence without asserting ungrounded factual claims.
                                        </div>
                                    </div>
                                ) : (
                                    <div className="claim-cards-stack">
                                        {auditableAnswer.claims?.map((claim, idx) => {
                                            const isVerified = claim.status === 'SUPPORTED';
                                            return (
                                                <div
                                                    key={claim.claim_id || idx}
                                                    className={`claim-audit-card ${isVerified ? 'verified-card' : 'unsupported-card'}`}
                                                >
                                                    <div className="claim-card-top-row">
                                                        <span className="claim-number-pill">Claim {idx + 1}</span>
                                                        <span className={`claim-status-pill ${isVerified ? 'pill-verified' : 'pill-unsupported'}`}>
                                                            {isVerified ? (
                                                                <>
                                                                    <CheckCircle2 size={12} />
                                                                    <span>[VERIFIED] ({Math.round(claim.confidence_score * 100)}%)</span>
                                                                </>
                                                            ) : (
                                                                <>
                                                                    <AlertCircle size={12} />
                                                                    <span>[UNSUPPORTED]</span>
                                                                </>
                                                            )}
                                                        </span>
                                                    </div>

                                                    <div className="claim-assertion-text">
                                                        "{claim.claim_text}"
                                                    </div>

                                                    {isVerified ? (
                                                        <div className="claim-provenance-row">
                                                            <div className="claim-source-tag">
                                                                <FileText size={12} />
                                                                <span>{claim.document_name}</span>
                                                                <span className="page-tag">p. {claim.page_number}</span>
                                                            </div>
                                                            <button
                                                                type="button"
                                                                className="btn-open-pdf-page"
                                                                onClick={() => handleOpenPdfPage(claim.document_name, claim.page_number, claim.exact_supporting_passage)}
                                                                title={`Open ${claim.document_name} at Page ${claim.page_number}`}
                                                            >
                                                                <Eye size={12} />
                                                                <span>Open Page {claim.page_number}</span>
                                                            </button>
                                                        </div>
                                                    ) : (
                                                        <div className="claim-unverified-warning">
                                                            <AlertCircle size={13} />
                                                            <span>{claim.unsupported_reason || "No retrieved document chunk contains verified evidence supporting this factual claim."}</span>
                                                        </div>
                                                    )}

                                                    {isVerified && claim.exact_supporting_passage && (
                                                        <div className="claim-passage-snippet">
                                                            <span className="passage-tag-label">Verbatim Evidence:</span>
                                                            <blockquote className="passage-quote-text">
                                                                "{claim.exact_supporting_passage}"
                                                            </blockquote>
                                                        </div>
                                                    )}
                                                </div>
                                            );
                                        })}
                                    </div>
                                )}
                            </div>
                        </div>
                    )}
                </div>
            </div>

            {/* ── EVIDENCE REVIEW SURFACE ── */}
            <aside className="research-inspector-col" aria-label="Research Inspector">
                <div className="inspector-container">
                    <div className="inspector-heading">
                        <span>Research record</span>
                        <p>Inspect the sources, retrieval path, and potential disagreements behind this answer.</p>
                    </div>
                    {/* Tab Navigation */}
                    <nav className="inspector-tabs-nav" role="tablist">
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeTab === 'evidence'}
                            className={`inspector-tab-btn ${activeTab === 'evidence' ? 'active' : ''}`}
                            onClick={() => setActiveTab('evidence')}
                        >
                            <FileText size={14} />
                            <span>Evidence</span>
                            <em>{auditableAnswer?.evidence?.length || 0}</em>
                        </button>
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeTab === 'trace'}
                            className={`inspector-tab-btn ${activeTab === 'trace' ? 'active' : ''}`}
                            onClick={() => setActiveTab('trace')}
                        >
                            <Layers size={14} />
                            <span>Retrieval &amp; Evidence Trace</span>
                        </button>
                        <button
                            type="button"
                            role="tab"
                            aria-selected={activeTab === 'conflicts'}
                            className={`inspector-tab-btn ${activeTab === 'conflicts' ? 'active' : ''}`}
                            onClick={() => setActiveTab('conflicts')}
                        >
                            <Scale size={14} />
                            <span>Conflicts</span>
                            <em>{auditableAnswer?.conflicts?.confirmed_conflicts?.length || 0}</em>
                        </button>
                    </nav>

                    {/* Inspector Scrollable Body */}
                    <div className="inspector-tab-body">
                        {/* ── TAB 1: EVIDENCE ── */}
                        {activeTab === 'evidence' && (
                            <div className="inspector-evidence-pane">
                                {!auditableAnswer?.evidence || auditableAnswer.evidence.length === 0 ? (
                                    <div className="inspector-empty-state">
                                        <FileText size={28} className="empty-inspector-icon" />
                                        <h4>No Evidence Loaded</h4>
                                        <p>Run a research query to inspect retrieved evidence passages, methods, and scores.</p>
                                    </div>
                                ) : (
                                    <div className="evidence-items-list">
                                        {auditableAnswer.evidence.map((chunk, i) => (
                                            <div key={chunk.chunk_id || i} className="evidence-chunk-item">
                                                <div className="chunk-item-header">
                                                    <div className="chunk-source-group">
                                                        <FileText size={12} className="text-secondary" />
                                                        <span className="chunk-doc-title">{chunk.document_name}</span>
                                                        <span className="chunk-page-pill">Page {chunk.page_number}</span>
                                                    </div>
                                                    <button
                                                        type="button"
                                                        className="btn-open-chunk-pdf"
                                                        onClick={() => handleOpenPdfPage(chunk.document_name, chunk.page_number, chunk.source_text)}
                                                        title={`Open Page ${chunk.page_number}`}
                                                    >
                                                        <Eye size={12} />
                                                        <span>View p. {chunk.page_number}</span>
                                                    </button>
                                                </div>

                                                <div className="chunk-meta-strip">
                                                    <span className="meta-tag">Method: {chunk.retrieval_method || 'RRF'}</span>
                                                    {typeof chunk.retrieval_score === 'number' && (
                                                        <span className="meta-tag">Score: {chunk.retrieval_score.toFixed(4)}</span>
                                                    )}
                                                    {chunk.chunk_id && (
                                                        <span className="meta-tag chunk-id-tag">ID: {chunk.chunk_id.slice(-8)}</span>
                                                    )}
                                                </div>

                                                <p className="chunk-passage-text">
                                                    "{chunk.source_text}"
                                                </p>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        )}

                        {/* ── TAB 2: RETRIEVAL TRACE ── */}
                        {activeTab === 'trace' && (
                            <div className="inspector-trace-pane">
                                {!auditableAnswer?.trace ? (
                                    <div className="inspector-empty-state">
                                        <Layers size={28} className="empty-inspector-icon" />
                                        <h4>No Trace Available</h4>
                                        <p>Run a query to view observable retrieval and evidence pipeline operations.</p>
                                    </div>
                                ) : (
                                    <div className="trace-pipeline-flow">
                                        {/* Stage 1: Query & Intent Analysis */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">1</span>
                                                <strong>Intent Analysis</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Detected Intent: <code>{auditableAnswer.trace.detected_intent || 'NORMAL_QUERY'}</code></span>
                                                <span className="trace-kv">Documents Scoped: <code>{auditableAnswer.trace.documents_searched?.join(', ') || 'All'}</code></span>
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 2: Route Selection */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">2</span>
                                                <strong>Route Selection</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Selected Route: <code>{auditableAnswer.trace.selected_retrieval_route}</code></span>
                                                {auditableAnswer.trace.toc_chapter_route && (
                                                    <span className="trace-kv">TOC / Chapter Span: <code>Chapter {auditableAnswer.trace.toc_chapter_route.chapter} (Pages {auditableAnswer.trace.toc_chapter_route.start_page}–{auditableAnswer.trace.toc_chapter_route.end_page})</code></span>
                                                )}
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 3: BM25 Lexical Retrieval */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">3</span>
                                                <strong>BM25 Lexical Retrieval</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Candidate Passages: <strong>{auditableAnswer.trace.bm25_candidates?.length || 0}</strong></span>
                                                {auditableAnswer.trace.bm25_candidates?.length > 0 && (
                                                    <span className="trace-kv">Top Match: <code>{auditableAnswer.trace.bm25_candidates[0].document_name} p.{auditableAnswer.trace.bm25_candidates[0].page_number} (score: {typeof auditableAnswer.trace.bm25_candidates[0].score === 'number' ? auditableAnswer.trace.bm25_candidates[0].score.toFixed(3) : auditableAnswer.trace.bm25_candidates[0].score})</code></span>
                                                )}
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 4: Dense Vector Retrieval */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">4</span>
                                                <strong>Dense Vector Retrieval</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Dense Candidates: <strong>{auditableAnswer.trace.dense_candidates?.length || 0}</strong></span>
                                                {auditableAnswer.trace.dense_candidates?.length > 0 && (
                                                    <span className="trace-kv">Top Embedding: <code>{auditableAnswer.trace.dense_candidates[0].document_name} p.{auditableAnswer.trace.dense_candidates[0].page_number} (score: {typeof auditableAnswer.trace.dense_candidates[0].score === 'number' ? auditableAnswer.trace.dense_candidates[0].score.toFixed(3) : auditableAnswer.trace.dense_candidates[0].score})</code></span>
                                                )}
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 5: Reciprocal Rank Fusion (RRF, k=60) */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">5</span>
                                                <strong>Reciprocal Rank Fusion (k=60)</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Fused Chunks: <strong>{auditableAnswer.trace.rrf_fusion?.length || 0}</strong></span>
                                                <div className="rrf-candidates-list">
                                                    {auditableAnswer.trace.rrf_fusion?.slice(0, 5).map((rf, rIdx) => (
                                                        <div key={rIdx} className="rrf-item-row">
                                                            <span className="rrf-rank">#{rf.rank || rIdx + 1}</span>
                                                            <span className="rrf-doc">{rf.document_name} p.{rf.page_number}</span>
                                                            <span className="rrf-score">{rf.rrf_score || rf.score}</span>
                                                        </div>
                                                    ))}
                                                </div>
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 6: Evidence Selection */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">6</span>
                                                <strong>Evidence Selection</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Selected Evidence Chunks: <strong>{auditableAnswer.evidence?.length || 0}</strong></span>
                                                <span className="trace-kv">Context Size: <strong>{auditableAnswer.trace.final_context?.length || 0} chars</strong></span>
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 7: Grounded Answer & Citation Verification */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">7</span>
                                                <strong>Citation Verification Audit</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Claims Extracted: <strong>{auditableAnswer.claims?.length || 0}</strong></span>
                                                <span className="trace-kv text-success">
                                                    Verified (SUPPORTED): <strong>{auditableAnswer.claims?.filter(c => c.status === 'SUPPORTED').length || 0}</strong>
                                                </span>
                                                <span className="trace-kv text-warning">
                                                    Unverified (UNSUPPORTED): <strong>{auditableAnswer.claims?.filter(c => c.status === 'UNSUPPORTED').length || 0}</strong>
                                                </span>
                                            </div>
                                        </div>

                                        <div className="trace-flow-arrow">↓</div>

                                        {/* Stage 8: Conflict Detection */}
                                        <div className="trace-node-box">
                                            <div className="trace-node-title">
                                                <span className="step-num">8</span>
                                                <strong>Conflict Detection</strong>
                                            </div>
                                            <div className="trace-node-details">
                                                <span className="trace-kv">Evaluation Status: <strong>{auditableAnswer.conflicts?.has_conflicts ? 'Cross-Document Conflicts Flagged' : 'Supported / No Conflicts'}</strong></span>
                                                <span className="trace-kv">Comparisons: <strong>{auditableAnswer.conflicts?.total_comparisons || 0} pair(s) evaluated</strong></span>
                                                {auditableAnswer.conflicts?.confirmed_conflicts?.length > 0 && (
                                                    <span className="trace-kv text-danger">Confirmed Conflicts: <strong>{auditableAnswer.conflicts.confirmed_conflicts.length}</strong></span>
                                                )}
                                                {auditableAnswer.conflicts?.possible_conflicts?.length > 0 && (
                                                    <span className="trace-kv text-warning">Possible Conflicts: <strong>{auditableAnswer.conflicts.possible_conflicts.length}</strong></span>
                                                )}
                                            </div>
                                        </div>
                                    </div>
                                )}
                            </div>
                        )}

                        {/* ── TAB 3: CONFLICTS ── */}
                        {activeTab === 'conflicts' && (
                            <div className="inspector-conflicts-pane">
                                {!auditableAnswer?.conflicts ? (
                                    <div className="inspector-empty-state">
                                        <Scale size={28} className="empty-inspector-icon" />
                                        <h4>No Conflict Analysis</h4>
                                        <p>Cross-document conflicts are evaluated across multiple selected documents.</p>
                                    </div>
                                ) : (
                                    (() => {
                                        const comparisons = [
                                            ...(auditableAnswer.conflicts.confirmed_conflicts || []).map(c => ({ ...c, badgeStatus: 'CONFIRMED_CONFLICT', badgeClass: 'badge-danger', cardClass: 'confirmed' })),
                                            ...(auditableAnswer.conflicts.possible_conflicts || []).map(c => ({ ...c, badgeStatus: 'POSSIBLE_CONFLICT', badgeClass: 'badge-warning', cardClass: 'possible' })),
                                            ...(auditableAnswer.conflicts.not_comparable_pairs || []).map(c => ({ ...c, badgeStatus: 'NOT_COMPARABLE', badgeClass: 'badge-info', cardClass: 'not-comparable' })),
                                            ...(auditableAnswer.conflicts.supported_pairs || []).map(c => ({ ...c, badgeStatus: 'SUPPORTED', badgeClass: 'badge-success', cardClass: 'supported' }))
                                        ];

                                        if (comparisons.length === 0) {
                                            return (
                                                <div className="conflicts-clean-state">
                                                    <CheckCircle2 size={32} className="text-success" />
                                                    <h4>No Conflicts Detected</h4>
                                                    <p>All extracted assertions across analyzed documents are consistent or mutually supportive.</p>
                                                    <div className="conflicts-stat-pill">
                                                        Total Comparisons: {auditableAnswer.conflicts.total_comparisons || 0}
                                                    </div>
                                                </div>
                                            );
                                        }

                                        return (
                                            <div className="conflicts-items-list">
                                                {comparisons.map((comp, idx) => (
                                                    <div key={`conf-${idx}`} className={`conflict-comparison-card ${comp.cardClass}`}>
                                                        <div className="conflict-card-status">
                                                            <span className={comp.badgeClass}>[{comp.badgeStatus}]</span>
                                                        </div>

                                                        <div className="conflict-sources-comparison">
                                                            <div className="conflict-source-box">
                                                                <div className="source-header">
                                                                    <strong>Source A:</strong> {comp.claim_a.document_name} (p. {comp.claim_a.page_number})
                                                                </div>
                                                                <p className="source-claim-text">"{comp.claim_a.raw_text}"</p>
                                                                <button
                                                                    type="button"
                                                                    className="btn-link-sm"
                                                                    onClick={() => handleOpenPdfPage(comp.claim_a.document_name, comp.claim_a.page_number, comp.claim_a.raw_text)}
                                                                >
                                                                    Open Source A (p. {comp.claim_a.page_number})
                                                                </button>
                                                            </div>

                                                            <div className="conflict-versus-divider">VS</div>

                                                            <div className="conflict-source-box">
                                                                <div className="source-header">
                                                                    <strong>Source B:</strong> {comp.claim_b.document_name} (p. {comp.claim_b.page_number})
                                                                </div>
                                                                <p className="source-claim-text">"{comp.claim_b.raw_text}"</p>
                                                                <button
                                                                    type="button"
                                                                    className="btn-link-sm"
                                                                    onClick={() => handleOpenPdfPage(comp.claim_b.document_name, comp.claim_b.page_number, comp.claim_b.raw_text)}
                                                                >
                                                                    Open Source B (p. {comp.claim_b.page_number})
                                                                </button>
                                                            </div>
                                                        </div>

                                                        {comp.differing_dimensions?.length > 0 && (
                                                            <div className="diff-dimensions-bar">
                                                                <span className="diff-dim-label">Differing Context:</span>
                                                                {comp.differing_dimensions.map(dim => (
                                                                    <span key={dim} className="diff-dim-tag">{dim}</span>
                                                                ))}
                                                            </div>
                                                        )}

                                                        <div className="conflict-explanation-box">
                                                            <span className="exp-label">Explanation:</span>
                                                            <p>{comp.explanation}</p>
                                                        </div>
                                                    </div>
                                                ))}
                                            </div>
                                        );
                                    })()
                                )}
                            </div>
                        )}
                    </div>
                </div>
            </aside>

            {/* ── PDF VIEWER MODAL ── */}
            <PdfViewerModal
                isOpen={pdfModalOpen}
                onClose={() => setPdfModalOpen(false)}
                documentName={pdfViewerDoc}
                initialPage={pdfViewerPage}
                supportingPassage={pdfViewerPassage}
            />
        </div>
    );
}
