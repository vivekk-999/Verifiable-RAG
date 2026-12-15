import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
    FileText,
    Search,
    Plus,
    RefreshCw,
    Trash2,
    Eye,
    MessageSquare,
    ExternalLink,
    Download,
    Layers,
    BookOpen,
    AlertCircle,
    CheckCircle2,
    Clock,
    X,
    Filter,
    ArrowLeft,
    Sliders,
    ChevronRight,
    Copy,
    Check
} from 'lucide-react';
import { useParams, useNavigate } from 'react-router-dom';
import {
    fetchFiles,
    fetchFileDetails,
    deleteFile,
    reprocessFile,
    fetchDocumentPages,
    fetchDocumentChunks
} from '../api';
import UploadModal from './UploadModal';
import PdfViewerModal from './PdfViewerModal';
import ConfirmDialog from './ConfirmDialog';
import LoadingState from './LoadingState';
import EmptyState from './EmptyState';
import ErrorState from './ErrorState';

export default function DocumentsView({
    files = [],
    onFilesChange,
    showToast
}) {
    const { documentId: routeDocId, pageNumber: routePageNum } = useParams();
    const navigate = useNavigate();

    // ─── Local State ──────────────────────────────────────────────────────────
    const [searchTerm, setSearchTerm] = useState('');
    const [statusFilter, setStatusFilter] = useState('ALL'); // 'ALL' | 'READY' | 'PROCESSING' | 'FAILED'
    const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
    const [isLoadingList, setIsLoadingList] = useState(false);
    const [listError, setListError] = useState(null);

    // Reprocess state
    const [reprocessingId, setReprocessingId] = useState(null);

    // Delete confirmation state
    const [deleteTarget, setDeleteTarget] = useState(null); // { id, name }

    // Selected document details view
    const [selectedDocId, setSelectedDocId] = useState(routeDocId || null);
    const [docDetails, setDocDetails] = useState(null);
    const [isLoadingDetails, setIsLoadingDetails] = useState(false);
    const [detailsError, setDetailsError] = useState(null);

    // Details tabs: 'toc' | 'pages' | 'chunks'
    const [detailsTab, setDetailsTab] = useState('toc');
    const [pagesData, setPagesData] = useState([]);
    const [chunksData, setChunksData] = useState([]);
    const [isLoadingPages, setIsLoadingPages] = useState(false);
    const [isLoadingChunks, setIsLoadingChunks] = useState(false);

    // PDF Viewer Modal State
    const [pdfModalOpen, setPdfModalOpen] = useState(false);
    const [pdfViewerDoc, setPdfViewerDoc] = useState('');
    const [pdfViewerPage, setPdfViewerPage] = useState(1);
    const [pdfViewerPassage, setPdfViewerPassage] = useState('');
    const [pdfViewerTotalPages, setPdfViewerTotalPages] = useState(null);

    // Sync route parameters
    useEffect(() => {
        if (routeDocId) {
            setSelectedDocId(routeDocId);
        } else {
            setSelectedDocId(null);
            setDocDetails(null);
        }
    }, [routeDocId]);

    // Handle deep-link to page: /documents/:documentId/page/:pageNumber
    useEffect(() => {
        if (routeDocId && routePageNum) {
            const p = parseInt(routePageNum, 10);
            if (!isNaN(p) && p >= 1) {
                setPdfViewerDoc(routeDocId);
                setPdfViewerPage(p);
                setPdfViewerPassage('');
                setPdfModalOpen(true);
            }
        }
    }, [routeDocId, routePageNum]);

    // ─── Fetch Document Details ───────────────────────────────────────────────
    const loadDocumentDetails = useCallback(async (docId) => {
        if (!docId) return;
        setIsLoadingDetails(true);
        setDetailsError(null);
        try {
            const data = await fetchFileDetails(docId);
            setDocDetails(data);
            if (data.total_pages) {
                setPdfViewerTotalPages(data.total_pages);
            }
        } catch (err) {
            console.error('Failed to load document details:', err);
            setDetailsError(err.message || 'Could not load document metadata');
        } finally {
            setIsLoadingDetails(false);
        }
    }, []);

    // ─── Fetch Page Store records for selected document ───────────────────────
    const loadDocumentPages = useCallback(async (docId) => {
        if (!docId) return;
        setIsLoadingPages(true);
        try {
            const res = await fetchDocumentPages(docId, 100, 0);
            setPagesData(res.pages || []);
        } catch (err) {
            console.error('Failed to load document pages:', err);
            setPagesData([]);
        } finally {
            setIsLoadingPages(false);
        }
    }, []);

    // ─── Fetch Chunks records for selected document ───────────────────────────
    const loadDocumentChunks = useCallback(async (docId) => {
        if (!docId) return;
        setIsLoadingChunks(true);
        try {
            const res = await fetchDocumentChunks(docId, 100, 0);
            setChunksData(res.chunks || []);
        } catch (err) {
            console.error('Failed to load document chunks:', err);
            setChunksData([]);
        } finally {
            setIsLoadingChunks(false);
        }
    }, []);

    useEffect(() => {
        if (selectedDocId) {
            void loadDocumentDetails(selectedDocId);
            void loadDocumentPages(selectedDocId);
            void loadDocumentChunks(selectedDocId);
        }
    }, [selectedDocId, loadDocumentDetails, loadDocumentPages, loadDocumentChunks]);

    // ─── Actions: Open PDF ───────────────────────────────────────────────────
    const handleOpenPdf = (docName, pageNum = 1, passage = '', totalP = null) => {
        setPdfViewerDoc(docName);
        setPdfViewerPage(parseInt(pageNum, 10) || 1);
        setPdfViewerPassage(passage);
        if (totalP) setPdfViewerTotalPages(totalP);
        setPdfModalOpen(true);
    };

    // ─── Actions: Ask in Research ────────────────────────────────────────────
    const handleAskInResearch = (docName) => {
        navigate('/', { state: { selectedDoc: docName } });
    };

    // ─── Actions: Reprocess ──────────────────────────────────────────────────
    const handleReprocess = async (docId, docName) => {
        const target = docId || docName;
        setReprocessingId(target);
        try {
            await reprocessFile(target);
            showToast?.(`Reprocessing started for "${docName}". Indexing in background...`, 'info');
            if (onFilesChange) await onFilesChange();
            if (selectedDocId) await loadDocumentDetails(selectedDocId);
        } catch (err) {
            console.error('Reprocess failed:', err);
            showToast?.(`Reprocess failed: ${err.message}`, 'error');
        } finally {
            setReprocessingId(null);
        }
    };

    // ─── Actions: Delete ─────────────────────────────────────────────────────
    const handleConfirmDelete = async () => {
        if (!deleteTarget) return;
        const { id, name } = deleteTarget;
        try {
            await deleteFile(id || name);
            showToast?.(`"${name}" and all indexed evidence permanently deleted.`, 'success');
            setDeleteTarget(null);
            if (selectedDocId === id || selectedDocId === name) {
                navigate('/documents');
                setSelectedDocId(null);
                setDocDetails(null);
            }
            if (onFilesChange) await onFilesChange();
        } catch (err) {
            console.error('Delete failed:', err);
            showToast?.(`Failed to delete document: ${err.message}`, 'error');
        }
    };

    // ─── Filtered Document List ──────────────────────────────────────────────
    const filteredFiles = useMemo(() => {
        return files.filter(f => {
            const name = f.filename || f.name || f.document_id || '';
            const matchesSearch = !searchTerm.trim() ||
                name.toLowerCase().includes(searchTerm.toLowerCase()) ||
                (f.file_type && f.file_type.toLowerCase().includes(searchTerm.toLowerCase())) ||
                (f.status && f.status.toLowerCase().includes(searchTerm.toLowerCase()));

            const status = (f.status || f.stage || '').toUpperCase();
            const matchesStatus = statusFilter === 'ALL' ||
                (statusFilter === 'READY' && status === 'READY') ||
                (statusFilter === 'PROCESSING' && (status.includes('PROCESS') || status.includes('EXTRACT') || status.includes('CHUNK'))) ||
                (statusFilter === 'FAILED' && status.includes('FAIL'));

            return matchesSearch && matchesStatus;
        });
    }, [files, searchTerm, statusFilter]);

    // ─── RENDER: DOCUMENT DETAILS VIEW (/documents/:id) ──────────────────────
    if (selectedDocId) {
        const activeName = docDetails?.filename || selectedDocId;
        const activeDocId = docDetails?.document_id || selectedDocId;
        const totalP = docDetails?.total_pages || docDetails?.page_count || 0;
        const totalC = docDetails?.chunk_count || 0;
        const status = (docDetails?.status || 'READY').toUpperCase();
        const isReady = status === 'READY';
        const isProcessing = status.includes('PROCESS') || status.includes('EXTRACT') || status.includes('CHUNK');

        return (
            <div className="doc-manager-page">
                {/* Details Breadcrumb & Header */}
                <div className="doc-details-header-bar">
                    <div className="doc-breadcrumb-group">
                        <button
                            type="button"
                            className="btn-back-crumb"
                            onClick={() => {
                                navigate('/documents');
                                setSelectedDocId(null);
                                setDocDetails(null);
                            }}
                            title="Back to Document Library"
                        >
                            <ArrowLeft size={14} />
                            <span>Documents</span>
                        </button>
                        <span className="crumb-sep">/</span>
                        <span className="crumb-current" title={activeName}>
                            {activeName}
                        </span>
                    </div>

                    <div className="doc-details-top-actions">
                        <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => handleAskInResearch(activeName)}
                            title="Open in Research Workspace"
                        >
                            <MessageSquare size={13} />
                            <span>Ask / Research</span>
                        </button>

                        <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => handleOpenPdf(activeName, 1, '', totalP)}
                            title="Open Document PDF Preview"
                        >
                            <Eye size={13} />
                            <span>Open PDF</span>
                        </button>

                        <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => handleReprocess(activeDocId, activeName)}
                            disabled={reprocessingId === activeDocId || isProcessing}
                            title="Re-run extraction, page store, chunking, and embedding"
                        >
                            <RefreshCw size={13} className={reprocessingId === activeDocId ? 'animate-spin' : ''} />
                            <span>{reprocessingId === activeDocId ? 'Reprocessing...' : 'Reprocess'}</span>
                        </button>

                        <button
                            type="button"
                            className="btn-danger btn-sm"
                            onClick={() => setDeleteTarget({ id: activeDocId, name: activeName })}
                            title="Delete this document and all associated indexes"
                        >
                            <Trash2 size={13} />
                            <span>Delete</span>
                        </button>
                    </div>
                </div>

                {isLoadingDetails ? (
                    <LoadingState label="Loading document metadata & outline..." />
                ) : detailsError ? (
                    <ErrorState
                        title="Failed to Load Document Details"
                        message={detailsError}
                        onRetry={() => loadDocumentDetails(selectedDocId)}
                    />
                ) : (
                    <div className="doc-details-content-flow">
                        {/* Overview Stats Cards */}
                        <div className="doc-stats-grid">
                            <div className="doc-stat-card">
                                <span className="doc-stat-label">INDEX STATUS</span>
                                <div className="doc-stat-val-row">
                                    <span className={`status-pill ${isReady ? 'status-ready' : isProcessing ? 'status-processing' : 'status-failed'}`}>
                                        {isReady ? <CheckCircle2 size={12} /> : isProcessing ? <RefreshCw size={12} className="animate-spin" /> : <AlertCircle size={12} />}
                                        <span>{status}</span>
                                    </span>
                                </div>
                                <span className="doc-stat-sub">
                                    {docDetails?.status_details || (isReady ? 'Verified and ready for retrieval' : 'Indexing in progress')}
                                </span>
                            </div>

                            <div className="doc-stat-card">
                                <span className="doc-stat-label">TOTAL PAGES</span>
                                <div className="doc-stat-val">{totalP}</div>
                                <span className="doc-stat-sub">Persisted in Page Store</span>
                            </div>

                            <div className="doc-stat-card">
                                <span className="doc-stat-label">INDEXED CHUNKS</span>
                                <div className="doc-stat-val">{totalC}</div>
                                <span className="doc-stat-sub">Dense vectors & BM25 index</span>
                            </div>

                            <div className="doc-stat-card">
                                <span className="doc-stat-label">STORAGE SIZE</span>
                                <div className="doc-stat-val">
                                    {docDetails?.size_bytes ? `${(docDetails.size_bytes / 1024).toFixed(1)} KB` : 'Unknown'}
                                </div>
                                <span className="doc-stat-sub">{docDetails?.updated_at || 'Recently updated'}</span>
                            </div>
                        </div>

                        {/* Inspection Navigation Tabs */}
                        <div className="doc-inspection-tabs-bar">
                            <button
                                type="button"
                                className={`inspection-tab-btn ${detailsTab === 'toc' ? 'active' : ''}`}
                                onClick={() => setDetailsTab('toc')}
                            >
                                <BookOpen size={14} />
                                <span>Table of Contents ({docDetails?.toc?.length || 0})</span>
                            </button>

                            <button
                                type="button"
                                className={`inspection-tab-btn ${detailsTab === 'pages' ? 'active' : ''}`}
                                onClick={() => setDetailsTab('pages')}
                            >
                                <FileText size={14} />
                                <span>Page Store ({pagesData.length || totalP})</span>
                            </button>

                            <button
                                type="button"
                                className={`inspection-tab-btn ${detailsTab === 'chunks' ? 'active' : ''}`}
                                onClick={() => setDetailsTab('chunks')}
                            >
                                <Layers size={14} />
                                <span>Indexed Chunks ({chunksData.length || totalC})</span>
                            </button>
                        </div>

                        {/* TAB 1: TABLE OF CONTENTS / CHAPTERS */}
                        {detailsTab === 'toc' && (
                            <div className="inspection-panel-body">
                                {!docDetails?.toc || docDetails.toc.length === 0 ? (
                                    <div className="doc-section-empty">
                                        <BookOpen size={24} className="text-tertiary" />
                                        <p>No formal Table of Contents detected. Retrieval uses direct semantic chunk & page mapping.</p>
                                    </div>
                                ) : (
                                    <div className="toc-table-card">
                                        <table className="doc-toc-table">
                                            <thead>
                                                <tr>
                                                    <th>Chapter</th>
                                                    <th>Title</th>
                                                    <th>Page Span</th>
                                                    <th className="text-right">Action</th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {docDetails.toc.map((item, idx) => (
                                                    <tr key={idx}>
                                                        <td>
                                                            <span className="chapter-badge">Ch. {item.chapter}</span>
                                                        </td>
                                                        <td className="chapter-title-cell">
                                                            <strong>{item.title}</strong>
                                                        </td>
                                                        <td>
                                                            <span className="page-span-tag">
                                                                Pages {item.start_page}–{item.end_page}
                                                            </span>
                                                        </td>
                                                        <td className="text-right">
                                                            <button
                                                                type="button"
                                                                className="btn-link-sm"
                                                                onClick={() => handleOpenPdf(activeName, item.start_page, '', totalP)}
                                                                title={`Open PDF at Page ${item.start_page}`}
                                                            >
                                                                <Eye size={12} />
                                                                <span>Open Page {item.start_page}</span>
                                                            </button>
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                )}
                            </div>
                        )}

                        {/* TAB 2: PAGE STORE INSPECTION */}
                        {detailsTab === 'pages' && (
                            <div className="inspection-panel-body">
                                {isLoadingPages ? (
                                    <LoadingState label="Loading page store records..." />
                                ) : pagesData.length === 0 ? (
                                    <div className="doc-section-empty">
                                        <FileText size={24} className="text-tertiary" />
                                        <p>No page store records currently loaded.</p>
                                    </div>
                                ) : (
                                    <div className="pages-records-stack">
                                        {pagesData.map((p, idx) => (
                                            <div key={p.page_number || idx} className="page-inspection-card">
                                                <div className="page-card-top-row">
                                                    <div className="page-ident-group">
                                                        <span className="page-number-pill">Page {p.page_number}</span>
                                                        <span className="page-char-count">{p.char_count} chars</span>
                                                    </div>
                                                    <button
                                                        type="button"
                                                        className="btn-open-chunk-pdf"
                                                        onClick={() => handleOpenPdf(activeName, p.page_number, p.text, totalP)}
                                                        title={`Open Page ${p.page_number} in PDF Viewer`}
                                                    >
                                                        <Eye size={12} />
                                                        <span>View in PDF</span>
                                                    </button>
                                                </div>
                                                <p className="page-verbatim-snippet">
                                                    "{p.text ? (p.text.length > 240 ? p.text.slice(0, 240) + '...' : p.text) : 'No readable text content on page.'}"
                                                </p>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        )}

                        {/* TAB 3: CHUNKS INSPECTION */}
                        {detailsTab === 'chunks' && (
                            <div className="inspection-panel-body">
                                {isLoadingChunks ? (
                                    <LoadingState label="Loading indexed chunks..." />
                                ) : chunksData.length === 0 ? (
                                    <div className="doc-section-empty">
                                        <Layers size={24} className="text-tertiary" />
                                        <p>No chunk vectors found in collection.</p>
                                    </div>
                                ) : (
                                    <div className="chunks-records-stack">
                                        {chunksData.map((c, idx) => (
                                            <div key={c.chunk_id || idx} className="chunk-inspection-card">
                                                <div className="chunk-card-top-row">
                                                    <div className="chunk-ident-group">
                                                        <span className="chunk-page-pill">Page {c.page_number}</span>
                                                        <span className="chunk-id-tag">ID: {c.chunk_id.slice(-12)}</span>
                                                        {c.chapter && <span className="meta-tag">Ch. {c.chapter}</span>}
                                                    </div>
                                                    <button
                                                        type="button"
                                                        className="btn-open-chunk-pdf"
                                                        onClick={() => handleOpenPdf(activeName, c.page_number, c.text, totalP)}
                                                        title={`Open Page ${c.page_number} in PDF Viewer`}
                                                    >
                                                        <Eye size={12} />
                                                        <span>View in PDF</span>
                                                    </button>
                                                </div>
                                                <p className="chunk-verbatim-text">
                                                    "{c.text}"
                                                </p>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        )}
                    </div>
                )}

                {/* ── MODALS ── */}
                <PdfViewerModal
                    isOpen={pdfModalOpen}
                    onClose={() => setPdfModalOpen(false)}
                    documentName={pdfViewerDoc}
                    initialPage={pdfViewerPage}
                    supportingPassage={pdfViewerPassage}
                    totalPages={pdfViewerTotalPages}
                />

                <ConfirmDialog
                    isOpen={Boolean(deleteTarget)}
                    title="Delete Document & Index?"
                    message={`Are you sure you want to permanently delete "${deleteTarget?.name}"? This removes the physical file, Page Store records, dense vector embeddings, and BM25 index.`}
                    confirmLabel="Delete Document"
                    cancelLabel="Keep Document"
                    isDestructive={true}
                    onConfirm={handleConfirmDelete}
                    onCancel={() => setDeleteTarget(null)}
                />
            </div>
        );
    }

    // ─── RENDER: MAIN DOCUMENT LIBRARY LIST VIEW (/documents) ─────────────────
    return (
        <div className="doc-manager-page">
            {/* ── PAGE HEADER ── */}
            <header className="doc-manager-header">
                <div>
                    <h1 className="doc-page-title">Documents</h1>
                    <p className="doc-page-subtitle">
                        Manage indexed sources and inspect page-level evidence.
                    </p>
                </div>

                <div className="doc-header-action-group">
                    <button
                        type="button"
                        className="btn-primary"
                        onClick={() => setIsUploadModalOpen(true)}
                        title="Upload new document to index into corpus"
                    >
                        <Plus size={14} />
                        <span>Upload Document</span>
                    </button>
                </div>
            </header>

            {/* ── SEARCH & FILTER TOOLBAR ── */}
            <div className="doc-manager-toolbar">
                <div className="doc-search-box">
                    <Search size={15} className="doc-search-icon" />
                    <input
                        type="text"
                        className="doc-search-input"
                        placeholder="Search documents by name or metadata..."
                        value={searchTerm}
                        onChange={(e) => setSearchTerm(e.target.value)}
                    />
                    {searchTerm && (
                        <button
                            type="button"
                            className="doc-search-clear"
                            onClick={() => setSearchTerm('')}
                            title="Clear search"
                        >
                            <X size={14} />
                        </button>
                    )}
                </div>

                <div className="doc-toolbar-filters">
                    {/* Status Filter */}
                    <div className="status-filter-pills">
                        {[
                            { key: 'ALL', label: 'All Statuses' },
                            { key: 'READY', label: 'Ready' },
                            { key: 'PROCESSING', label: 'Processing' },
                            { key: 'FAILED', label: 'Failed' }
                        ].map(({ key, label }) => (
                            <button
                                key={key}
                                type="button"
                                className={`status-filter-btn ${statusFilter === key ? 'active' : ''}`}
                                onClick={() => setStatusFilter(key)}
                            >
                                {label}
                            </button>
                        ))}
                    </div>

                    <button
                        type="button"
                        className="btn-secondary btn-icon-only"
                        onClick={onFilesChange}
                        title="Refresh document list"
                    >
                        <RefreshCw size={14} />
                    </button>
                </div>
            </div>

            {/* ── DOCUMENT LIST BODY ── */}
            <div className="doc-library-body">
                {isLoadingList ? (
                    <LoadingState label="Loading indexed document library..." />
                ) : listError ? (
                    <ErrorState
                        title="Could Not Load Document Library"
                        message={listError}
                        onRetry={onFilesChange}
                    />
                ) : files.length === 0 ? (
                    <EmptyState
                        title="No indexed documents"
                        description="Upload a document to begin research."
                        actionLabel="Upload Document"
                        onAction={() => setIsUploadModalOpen(true)}
                    />
                ) : filteredFiles.length === 0 ? (
                    <div className="doc-search-empty-state">
                        <Search size={28} className="text-tertiary" />
                        <h4>No documents match "{searchTerm}"</h4>
                        <p>Try adjusting your search query or reset filters.</p>
                        <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => {
                                setSearchTerm('');
                                setStatusFilter('ALL');
                            }}
                        >
                            Clear Search & Filters
                        </button>
                    </div>
                ) : (
                    <div className="doc-table-card">
                        <table className="doc-library-table">
                            <thead>
                                <tr>
                                    <th>Document Name</th>
                                    <th>Type</th>
                                    <th>Size</th>
                                    <th>Pages</th>
                                    <th>Chunks</th>
                                    <th>Status</th>
                                    <th>Uploaded</th>
                                    <th className="text-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {filteredFiles.map((doc, idx) => {
                                    const docName = doc.filename || doc.name || `Document_${idx + 1}`;
                                    const docId = doc.document_id || doc.id || docName;
                                    const ext = doc.file_type || docName.split('.').pop().toUpperCase();
                                    const sizeStr = doc.size || (doc.size_bytes ? `${(doc.size_bytes / 1024).toFixed(1)} KB` : '—');
                                    const pagesCount = doc.total_pages || doc.page_count || 0;
                                    const chunkCount = doc.chunk_count || 0;
                                    const rawStatus = (doc.status || doc.stage || 'READY').toUpperCase();
                                    const isReady = rawStatus === 'READY';
                                    const isProcessing = rawStatus.includes('PROCESS') || rawStatus.includes('EXTRACT') || rawStatus.includes('CHUNK');
                                    const isReprocessing = reprocessingId === docId || reprocessingId === docName;

                                    return (
                                        <tr key={docId || idx} className="doc-row">
                                            {/* Document Name */}
                                            <td className="doc-name-cell">
                                                <div className="doc-name-wrap">
                                                    <FileText size={16} className="doc-row-icon" />
                                                    <button
                                                        type="button"
                                                        className="doc-name-btn"
                                                        onClick={() => {
                                                            navigate(`/documents/${encodeURIComponent(docId)}`);
                                                            setSelectedDocId(docId);
                                                        }}
                                                        title={`Inspect ${docName} details, outline, and chunks`}
                                                    >
                                                        {docName}
                                                    </button>
                                                </div>
                                            </td>

                                            {/* File Type */}
                                            <td>
                                                <span className="file-type-pill">{ext}</span>
                                            </td>

                                            {/* File Size */}
                                            <td className="doc-size-cell">{sizeStr}</td>

                                            {/* Page Count */}
                                            <td>
                                                <span className="doc-count-pill">{pagesCount} p.</span>
                                            </td>

                                            {/* Chunk Count */}
                                            <td>
                                                <span className="doc-count-pill">{chunkCount} chunks</span>
                                            </td>

                                            {/* Index Status */}
                                            <td>
                                                <span className={`status-pill ${isReady ? 'status-ready' : isProcessing || isReprocessing ? 'status-processing' : 'status-failed'}`}>
                                                    {isReady ? (
                                                        <CheckCircle2 size={11} />
                                                    ) : isProcessing || isReprocessing ? (
                                                        <RefreshCw size={11} className="animate-spin" />
                                                    ) : (
                                                        <AlertCircle size={11} />
                                                    )}
                                                    <span>{isReprocessing ? 'PROCESSING' : rawStatus}</span>
                                                </span>
                                            </td>

                                            {/* Upload Date */}
                                            <td className="doc-date-cell">
                                                {doc.uploaded_on || 'Recently'}
                                            </td>

                                            {/* Actions */}
                                            <td className="text-right">
                                                <div className="doc-row-actions">
                                                    <button
                                                        type="button"
                                                        className="btn-action-icon"
                                                        onClick={() => handleOpenPdf(docName, 1, '', pagesCount)}
                                                        title="Open in PDF Viewer"
                                                        aria-label="Open PDF"
                                                    >
                                                        <Eye size={14} />
                                                    </button>

                                                    <button
                                                        type="button"
                                                        className="btn-action-icon"
                                                        onClick={() => {
                                                            navigate(`/documents/${encodeURIComponent(docId)}`);
                                                            setSelectedDocId(docId);
                                                        }}
                                                        title="Inspect Document Details & Outline"
                                                        aria-label="Inspect Details"
                                                    >
                                                        <BookOpen size={14} />
                                                    </button>

                                                    <button
                                                        type="button"
                                                        className="btn-action-icon"
                                                        onClick={() => handleAskInResearch(docName)}
                                                        title="Ask / Research this document"
                                                        aria-label="Ask in Research"
                                                    >
                                                        <MessageSquare size={14} />
                                                    </button>

                                                    <button
                                                        type="button"
                                                        className="btn-action-icon"
                                                        onClick={() => handleReprocess(docId, docName)}
                                                        disabled={isReprocessing || isProcessing}
                                                        title="Reprocess Document"
                                                        aria-label="Reprocess"
                                                    >
                                                        <RefreshCw size={14} className={isReprocessing ? 'animate-spin' : ''} />
                                                    </button>

                                                    <button
                                                        type="button"
                                                        className="btn-action-icon delete-icon"
                                                        onClick={() => setDeleteTarget({ id: docId, name: docName })}
                                                        title="Delete Document"
                                                        aria-label="Delete Document"
                                                    >
                                                        <Trash2 size={14} />
                                                    </button>
                                                </div>
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>

            {/* ── MODALS ── */}
            <UploadModal
                isOpen={isUploadModalOpen}
                onClose={() => setIsUploadModalOpen(false)}
                onUploadSuccess={async (filename) => {
                    setIsUploadModalOpen(false);
                    showToast?.(`File "${filename}" uploaded and is being indexed.`, 'success');
                    if (onFilesChange) await onFilesChange();
                }}
            />

            <PdfViewerModal
                isOpen={pdfModalOpen}
                onClose={() => setPdfModalOpen(false)}
                documentName={pdfViewerDoc}
                initialPage={pdfViewerPage}
                supportingPassage={pdfViewerPassage}
                totalPages={pdfViewerTotalPages}
            />

            <ConfirmDialog
                isOpen={Boolean(deleteTarget)}
                title="Delete Document & Index?"
                message={`Are you sure you want to permanently delete "${deleteTarget?.name}"? This removes the physical file, Page Store records, dense vector embeddings, and BM25 index.`}
                confirmLabel="Delete Document"
                cancelLabel="Keep Document"
                isDestructive={true}
                onConfirm={handleConfirmDelete}
                onCancel={() => setDeleteTarget(null)}
            />
        </div>
    );
}
