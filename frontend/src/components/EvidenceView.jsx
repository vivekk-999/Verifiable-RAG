import React, { useState, useEffect } from 'react';
import {
    BookOpen, Search, FileText, ExternalLink, Layers,
    CheckCircle2, Clock, Scale, Info, Filter, ArrowUpRight
} from 'lucide-react';
import PdfViewerModal from './PdfViewerModal';
import { retrieveResearchEvidence } from '../api';

export default function EvidenceView({
    files = [],
    showToast
}) {
    const [selectedDoc, setSelectedDoc] = useState(() => {
        if (files.length > 0) return files[0].filename || files[0].name;
        return 'A_Course_in_Python.pdf';
    });
    const [searchQuery, setSearchQuery] = useState('functions loops data structures page');
    const [retrievalMethod, setRetrievalMethod] = useState('all');
    const [isLoading, setIsLoading] = useState(false);
    const [evidenceChunks, setEvidenceChunks] = useState([]);
    const [selectedChunk, setSelectedChunk] = useState(null);

    // PDF Viewer Modal State
    const [pdfModalOpen, setPdfModalOpen] = useState(false);
    const [pdfViewerDoc, setPdfViewerDoc] = useState('');
    const [pdfViewerPage, setPdfViewerPage] = useState(1);
    const [pdfViewerPassage, setPdfViewerPassage] = useState('');

    useEffect(() => {
        if (files.length > 0 && !selectedDoc) {
            setSelectedDoc(files[0].filename || files[0].name);
        }
    }, [files, selectedDoc]);

    const handleFetchEvidence = async () => {
        if (!searchQuery.trim()) return;
        setIsLoading(true);
        try {
            const data = await retrieveResearchEvidence({
                query: searchQuery,
                documentNames: selectedDoc ? [selectedDoc] : [],
                topK: 12
            });
            setEvidenceChunks(data.evidence || []);
            if (data.evidence?.length > 0) {
                setSelectedChunk(data.evidence[0]);
            }
        } catch (err) {
            console.error('Failed to retrieve evidence:', err);
            showToast?.(`Failed to retrieve evidence: ${err.message}`, 'error');
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        handleFetchEvidence();
    }, [selectedDoc]);

    const handleOpenPdf = (docName, pageNum, passage = '') => {
        setPdfViewerDoc(docName || selectedDoc);
        setPdfViewerPage(parseInt(pageNum, 10) || 1);
        setPdfViewerPassage(passage);
        setPdfModalOpen(true);
    };

    const filteredChunks = evidenceChunks.filter(c => {
        if (retrievalMethod === 'all') return true;
        return (c.retrieval_method || '').toLowerCase().includes(retrievalMethod.toLowerCase());
    });

    return (
        <div className="research-workbench">
            <header className="research-header">
                <div className="research-header-left">
                    <div className="research-badge-pill">
                        <BookOpen size={14} className="text-primary" />
                        <span>EVIDENCE & TRACE EXPLORER</span>
                    </div>
                    <div className="research-title-group">
                        <h1 className="research-main-title">Page-Aware Observable Evidence Registry</h1>
                        <p className="research-subtitle">
                            Inspect verbatim source passages, page-anchored citations, and multi-method retrieval provenance.
                        </p>
                    </div>
                </div>

                <div className="research-header-actions">
                    <div className="evidence-filter-wrap">
                        <select
                            className="research-select"
                            value={selectedDoc}
                            onChange={(e) => setSelectedDoc(e.target.value)}
                        >
                            {files.map((f) => {
                                const name = f.filename || f.name;
                                return (
                                    <option key={name} value={name}>
                                        {name}
                                    </option>
                                );
                            })}
                        </select>
                    </div>
                </div>
            </header>

            {/* Query & Filter Toolbar */}
            <div className="evidence-toolbar">
                <div className="evidence-search-box">
                    <Search size={16} />
                    <input
                        type="text"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleFetchEvidence()}
                        placeholder="Search evidence chunks across pages or topics..."
                    />
                    <button
                        type="button"
                        className="research-run-btn"
                        onClick={handleFetchEvidence}
                        disabled={isLoading}
                    >
                        {isLoading ? 'Retrieving...' : 'Retrieve Evidence'}
                    </button>
                </div>

                <div className="evidence-method-filters">
                    <span className="filter-label"><Filter size={12} /> Method:</span>
                    {['all', 'page_index', 'bm25', 'dense', 'rrf_fusion'].map((method) => (
                        <button
                            key={method}
                            type="button"
                            className={`filter-chip ${retrievalMethod === method ? 'active' : ''}`}
                            onClick={() => setRetrievalMethod(method)}
                        >
                            {method.toUpperCase().replace('_', ' ')}
                        </button>
                    ))}
                </div>
            </div>

            {/* Main Split Layout: Left Chunk List, Right Chunk Details */}
            <div className="evidence-split-container">
                <div className="evidence-list-pane">
                    <div className="pane-header">
                        <h3>Retrieved Evidence Chunks ({filteredChunks.length})</h3>
                        <span className="pane-subtext">Click any chunk to inspect verbatim text and metadata</span>
                    </div>

                    <div className="evidence-cards-scroll">
                        {filteredChunks.length === 0 ? (
                            <div className="empty-state-card">
                                <BookOpen size={32} />
                                <p>No evidence chunks found for the current query.</p>
                            </div>
                        ) : (
                            filteredChunks.map((chunk, idx) => (
                                <div
                                    key={chunk.chunk_id || idx}
                                    className={`evidence-card-row ${selectedChunk?.chunk_id === chunk.chunk_id ? 'selected' : ''}`}
                                    onClick={() => setSelectedChunk(chunk)}
                                >
                                    <div className="evidence-card-top">
                                        <div className="evidence-doc-pill">
                                            <FileText size={12} />
                                            <span>{chunk.document_name}</span>
                                        </div>
                                        <span className="page-pill">Page {chunk.page_number}</span>
                                        <span className="method-pill">{chunk.retrieval_method}</span>
                                    </div>
                                    <p className="evidence-passage-snippet">
                                        "{chunk.source_text?.substring(0, 180)}..."
                                    </p>
                                    <div className="evidence-card-footer">
                                        <span className="score-label">Score: {typeof chunk.retrieval_score === 'number' ? chunk.retrieval_score.toFixed(4) : chunk.retrieval_score}</span>
                                        <button
                                            type="button"
                                            className="open-page-link"
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                handleOpenPdf(chunk.document_name, chunk.page_number, chunk.source_text);
                                            }}
                                        >
                                            <span>View Page {chunk.page_number}</span>
                                            <ArrowUpRight size={13} />
                                        </button>
                                    </div>
                                </div>
                            ))
                        )}
                    </div>
                </div>

                <div className="evidence-detail-pane">
                    {selectedChunk ? (
                        <div className="evidence-inspector-card">
                            <div className="inspector-header">
                                <div>
                                    <span className="inspector-tag">VERIFIABLE EVIDENCE RECORD</span>
                                    <h2>{selectedChunk.document_name} - Page {selectedChunk.page_number}</h2>
                                </div>
                                <button
                                    type="button"
                                    className="research-btn-primary"
                                    onClick={() => handleOpenPdf(selectedChunk.document_name, selectedChunk.page_number, selectedChunk.source_text)}
                                >
                                    <ExternalLink size={14} />
                                    <span>Open PDF to Page {selectedChunk.page_number}</span>
                                </button>
                            </div>

                            <div className="inspector-meta-grid">
                                <div className="meta-box">
                                    <span className="meta-title">DOCUMENT ID</span>
                                    <span className="meta-val">{selectedChunk.document_id}</span>
                                </div>
                                <div className="meta-box">
                                    <span className="meta-title">CHUNK ID</span>
                                    <span className="meta-val">{selectedChunk.chunk_id}</span>
                                </div>
                                <div className="meta-box">
                                    <span className="meta-title">PAGE NUMBER</span>
                                    <span className="meta-val highlight-page">{selectedChunk.page_number}</span>
                                </div>
                                <div className="meta-box">
                                    <span className="meta-title">RETRIEVAL METHOD</span>
                                    <span className="meta-val method-val">{selectedChunk.retrieval_method}</span>
                                </div>
                                <div className="meta-box">
                                    <span className="meta-title">SIMILARITY / RRF SCORE</span>
                                    <span className="meta-val score-val">
                                        {typeof selectedChunk.retrieval_score === 'number' ? selectedChunk.retrieval_score.toFixed(4) : selectedChunk.retrieval_score}
                                    </span>
                                </div>
                                <div className="meta-box">
                                    <span className="meta-title">SECTION / CHAPTER</span>
                                    <span className="meta-val">{selectedChunk.section_title || selectedChunk.chapter || 'Chapter Body'}</span>
                                </div>
                            </div>

                            <div className="verbatim-passage-section">
                                <div className="section-title-row">
                                    <Layers size={14} />
                                    <span>EXACT VERBATIM SOURCE PASSAGE</span>
                                </div>
                                <div className="verbatim-passage-content">
                                    {selectedChunk.source_text}
                                </div>
                            </div>
                        </div>
                    ) : (
                        <div className="empty-inspector-state">
                            <Info size={28} />
                            <p>Select any evidence chunk from the list on the left to inspect its page provenance, scores, and exact verbatim text.</p>
                        </div>
                    )}
                </div>
            </div>

            {/* PDF Viewer Modal */}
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
