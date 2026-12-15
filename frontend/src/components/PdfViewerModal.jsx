import React, { useState, useEffect } from 'react';
import {
    X,
    ExternalLink,
    Download,
    FileText,
    ChevronLeft,
    ChevronRight,
    Quote,
    Copy,
    Check,
    AlertTriangle,
    Search
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';

export const PdfViewerModal = ({
    isOpen,
    onClose,
    documentId,
    documentName,
    initialPage = 1,
    supportingPassage = '',
    totalPages = null,
    apiBaseUrl = 'http://127.0.0.1:8000'
}) => {
    const navigate = useNavigate();
    const [currentPage, setCurrentPage] = useState(initialPage || 1);
    const [pageInputValue, setPageInputValue] = useState(String(initialPage || 1));
    const [copied, setCopied] = useState(false);
    const [iframeError, setIframeError] = useState(false);
    const [showEvidencePanel, setShowEvidencePanel] = useState(Boolean(supportingPassage));

    const docIdentifier = documentId || documentName || 'Document';
    const displayName = documentName || documentId || 'Document';

    useEffect(() => {
        const page = parseInt(initialPage, 10) || 1;
        setCurrentPage(page);
        setPageInputValue(String(page));
        setIframeError(false);
        if (supportingPassage) {
            setShowEvidencePanel(true);
        }
    }, [initialPage, documentName, documentId, supportingPassage]);

    if (!isOpen || !docIdentifier) return null;

    const encodedIdentifier = encodeURIComponent(docIdentifier);
    const pdfViewUrl = `${apiBaseUrl}/documents/${encodedIdentifier}/view#page=${currentPage}`;
    const pdfDownloadUrl = `${apiBaseUrl}/documents/${encodedIdentifier}/download`;

    const handlePageSubmit = (e) => {
        e.preventDefault();
        const p = parseInt(pageInputValue, 10);
        if (!isNaN(p) && p >= 1) {
            const finalP = totalPages ? Math.min(p, totalPages) : p;
            setCurrentPage(finalP);
            setPageInputValue(String(finalP));
        } else {
            setPageInputValue(String(currentPage));
        }
    };

    const handleCopyEvidence = async () => {
        if (!supportingPassage) return;
        try {
            await navigator.clipboard.writeText(supportingPassage);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        } catch {
            // Fallback copy
            const textarea = document.createElement('textarea');
            textarea.value = supportingPassage;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        }
    };

    const handleOpenInResearch = () => {
        onClose();
        navigate('/', { state: { selectedDoc: displayName, promptHint: supportingPassage } });
    };

    return (
        <div className="modal-backdrop pdf-viewer-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="pdf-viewer-card" onClick={(e) => e.stopPropagation()}>
                {/* ── TOP HEADER BAR ── */}
                <header className="pdf-viewer-header">
                    <div className="pdf-viewer-title-group">
                        <div className="pdf-viewer-icon">
                            <FileText size={18} />
                        </div>
                        <div className="pdf-viewer-title-text">
                            <h3 className="pdf-viewer-filename" title={displayName}>
                                {displayName}
                            </h3>
                            <span className="pdf-viewer-page-badge">
                                Page {currentPage}{totalPages ? ` of ${totalPages}` : ''}
                            </span>
                        </div>
                    </div>

                    <div className="pdf-viewer-actions">
                        {/* Page Jump Controls */}
                        <div className="pdf-viewer-nav-group">
                            <button
                                type="button"
                                className="pdf-nav-btn"
                                onClick={() => {
                                    const next = Math.max(1, currentPage - 1);
                                    setCurrentPage(next);
                                    setPageInputValue(String(next));
                                }}
                                disabled={currentPage <= 1}
                                title="Previous Page"
                                aria-label="Previous Page"
                            >
                                <ChevronLeft size={16} />
                            </button>

                            <form onSubmit={handlePageSubmit} className="pdf-jump-form">
                                <span className="pdf-jump-label">p.</span>
                                <input
                                    type="text"
                                    className="pdf-page-input"
                                    value={pageInputValue}
                                    onChange={(e) => setPageInputValue(e.target.value)}
                                    onBlur={handlePageSubmit}
                                    aria-label="Current Page Number"
                                />
                                {totalPages && <span className="pdf-total-pages-label">/ {totalPages}</span>}
                            </form>

                            <button
                                type="button"
                                className="pdf-nav-btn"
                                onClick={() => {
                                    const next = totalPages ? Math.min(totalPages, currentPage + 1) : currentPage + 1;
                                    setCurrentPage(next);
                                    setPageInputValue(String(next));
                                }}
                                disabled={totalPages ? currentPage >= totalPages : false}
                                title="Next Page"
                                aria-label="Next Page"
                            >
                                <ChevronRight size={16} />
                            </button>
                        </div>

                        {supportingPassage && (
                            <button
                                type="button"
                                className={`btn-secondary btn-sm ${showEvidencePanel ? 'btn-active' : ''}`}
                                onClick={() => setShowEvidencePanel(!showEvidencePanel)}
                                title="Toggle Supporting Evidence Panel"
                            >
                                <Quote size={13} />
                                <span>Evidence</span>
                            </button>
                        )}

                        <a
                            href={pdfViewUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn-secondary btn-sm"
                            title="Open PDF in a new browser tab"
                        >
                            <ExternalLink size={13} />
                            <span>New Tab</span>
                        </a>

                        <a
                            href={pdfDownloadUrl}
                            download={displayName}
                            className="btn-secondary btn-sm"
                            title="Download original file"
                        >
                            <Download size={13} />
                            <span>Download</span>
                        </a>

                        <button
                            type="button"
                            className="pdf-viewer-close-btn"
                            onClick={onClose}
                            title="Close Viewer (Esc)"
                            aria-label="Close PDF Viewer"
                        >
                            <X size={18} />
                        </button>
                    </div>
                </header>

                {/* ── MAIN WORKSPACE BODY: PDF VIEWPORT + EVIDENCE PANEL ── */}
                <div className={`pdf-viewer-body-split ${showEvidencePanel && supportingPassage ? 'has-evidence' : 'no-evidence'}`}>
                    {/* LEFT: PDF IFRAME VIEWPORT */}
                    <div className="pdf-viewport-container">
                        {iframeError ? (
                            <div className="pdf-fallback-state">
                                <AlertTriangle size={36} className="text-warning" />
                                <h4>PDF Preview Unavailable</h4>
                                <p>The browser could not render the embedded PDF preview.</p>
                                <div className="pdf-fallback-actions">
                                    <a
                                        href={pdfViewUrl}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="btn-primary btn-sm"
                                    >
                                        <ExternalLink size={14} /> Open in Browser Tab
                                    </a>
                                    <a
                                        href={pdfDownloadUrl}
                                        download={displayName}
                                        className="btn-secondary btn-sm"
                                    >
                                        <Download size={14} /> Download Original File
                                    </a>
                                </div>
                            </div>
                        ) : (
                            <iframe
                                key={`${docIdentifier}-${currentPage}`}
                                src={pdfViewUrl}
                                title={`PDF Preview for ${displayName} on Page ${currentPage}`}
                                className="pdf-viewer-iframe"
                                onError={() => setIframeError(true)}
                            />
                        )}
                    </div>

                    {/* RIGHT: EVIDENCE PASSAGE INSPECTOR */}
                    {showEvidencePanel && supportingPassage && (
                        <aside className="pdf-evidence-inspector" aria-label="Supporting Evidence">
                            <div className="evidence-inspector-header">
                                <div className="evidence-inspector-title">
                                    <Quote size={14} className="text-accent" />
                                    <span>Verified Evidence</span>
                                </div>
                                <button
                                    type="button"
                                    className="btn-icon-sm"
                                    onClick={() => setShowEvidencePanel(false)}
                                    title="Collapse Evidence Panel"
                                >
                                    <X size={14} />
                                </button>
                            </div>

                            <div className="evidence-inspector-body">
                                <div className="evidence-meta-block">
                                    <div className="evidence-meta-row">
                                        <span className="ev-label">SOURCE:</span>
                                        <strong className="ev-value">{displayName}</strong>
                                    </div>
                                    <div className="evidence-meta-row">
                                        <span className="ev-label">PAGE:</span>
                                        <span className="ev-value ev-page-tag">Page {currentPage}</span>
                                    </div>
                                </div>

                                <div className="evidence-quote-block">
                                    <span className="evidence-quote-label">SUPPORTING EVIDENCE:</span>
                                    <blockquote className="evidence-verbatim-text">
                                        "{supportingPassage}"
                                    </blockquote>
                                </div>

                                <div className="evidence-actions-row">
                                    <button
                                        type="button"
                                        className="btn-secondary btn-sm w-full"
                                        onClick={handleCopyEvidence}
                                    >
                                        {copied ? <Check size={13} className="text-success" /> : <Copy size={13} />}
                                        <span>{copied ? 'Copied to Clipboard' : 'Copy Evidence'}</span>
                                    </button>

                                    <button
                                        type="button"
                                        className="btn-secondary btn-sm w-full"
                                        onClick={handleOpenInResearch}
                                        title="Research questions using this document in the Research Workspace"
                                    >
                                        <Search size={13} />
                                        <span>Open Research Query</span>
                                    </button>
                                </div>
                            </div>
                        </aside>
                    )}
                </div>
            </div>
        </div>
    );
};

export default PdfViewerModal;
