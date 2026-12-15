import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
    Search,
    Clock,
    FileText,
    ArrowUpRight,
    Download,
    CheckCircle2,
    AlertTriangle,
    AlertCircle,
    X,
    RefreshCw,
    ShieldCheck,
    Scale,
    Layers,
    Trash2
} from 'lucide-react';
import { fetchRecentResearchAudits, exportResearchAudit, fetchResearchAudit, clearResearchAudits } from '../api';
import LoadingState from './LoadingState';
import EmptyState from './EmptyState';
import ErrorState from './ErrorState';
import ConfirmDialog from './ConfirmDialog';

export default function HistoryView({ showToast }) {
    const navigate = useNavigate();

    // ─── Component State ──────────────────────────────────────────────────────
    const [audits, setAudits] = useState([]);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState(null);
    const [searchTerm, setSearchTerm] = useState('');
    const [exportingId, setExportingId] = useState(null); // `${auditId}-${format}`
    const [reopeningId, setReopeningId] = useState(null); // `${audit_id}`
    const [isConfirmClearOpen, setIsConfirmClearOpen] = useState(false);
    const [isClearing, setIsClearing] = useState(false);

    // ─── Fetch Audits ─────────────────────────────────────────────────────────
    const loadAudits = useCallback(async () => {
        setIsLoading(true);
        setError(null);
        try {
            const data = await fetchRecentResearchAudits(50);
            setAudits(data.audits || []);
        } catch (err) {
            console.error('Failed to load research audit history:', err);
            setError(err.message || 'Could not load research audits. Please try again.');
        } finally {
            setIsLoading(false);
        }
    }, []);

    useEffect(() => {
        void loadAudits();
    }, [loadAudits]);

    // ─── Filtered Audits ──────────────────────────────────────────────────────
    const filteredAudits = useMemo(() => {
        const term = searchTerm.trim().toLowerCase();
        if (!term) return audits;
        return audits.filter(a => {
            const q = (a.query || '').toLowerCase();
            const id = (a.audit_id || '').toLowerCase();
            const docs = (a.documents || []).join(' ').toLowerCase();
            return q.includes(term) || id.includes(term) || docs.includes(term);
        });
    }, [audits, searchTerm]);

    // ─── Reopen Handler ───────────────────────────────────────────────────────
    const handleReopen = async (audit) => {
        if (!audit?.audit_id) return;
        if (reopeningId) return; // Prevent duplicate clicks while fetching

        setReopeningId(audit.audit_id);
        try {
            // Fetch complete persisted audit directly from GET /api/research/audit/{audit_id}
            const completeAudit = await fetchResearchAudit(audit.audit_id);
            if (!completeAudit) {
                throw new Error('Audit record could not be loaded');
            }
            navigate('/', {
                state: {
                    auditRecord: completeAudit,
                    auditId: completeAudit.audit_id || audit.audit_id
                }
            });
        } catch (err) {
            console.error(`Failed to reopen audit ${audit.audit_id}:`, err);
            showToast?.(`Failed to load audit record: ${err.message || 'Network error'}`, 'error');
        } finally {
            setReopeningId(null);
        }
    };

    // ─── Clear History Handler ───────────────────────────────────────────────
    const handleClearHistory = async () => {
        if (isClearing) return;
        setIsClearing(true);
        try {
            const res = await clearResearchAudits();
            setIsConfirmClearOpen(false);
            await loadAudits();
            const count = res?.deleted_count ?? 0;
            showToast?.(`Cleared ${count} research audit record${count === 1 ? '' : 's'}.`, 'success');
        } catch (err) {
            console.error('Failed to clear research audits:', err);
            showToast?.(err.message || 'Failed to clear research history', 'error');
        } finally {
            setIsClearing(false);
        }
    };

    // ─── Export Handler ───────────────────────────────────────────────────────
    const handleExport = async (e, auditId, format = 'json') => {
        e.stopPropagation();
        const exportKey = `${auditId}-${format}`;
        setExportingId(exportKey);
        try {
            const data = await exportResearchAudit(auditId, format);
            let blob;
            let filename;
            if (format === 'markdown') {
                blob = new Blob([typeof data === 'string' ? data : JSON.stringify(data, null, 2)], { type: 'text/markdown;charset=utf-8' });
                filename = `${auditId}.md`;
            } else {
                blob = new Blob([typeof data === 'string' ? data : JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' });
                filename = `${auditId}.json`;
            }
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showToast?.(`Exported ${filename} successfully`, 'success');
        } catch (err) {
            console.error(`Export failed for ${auditId}:`, err);
            showToast?.(`Export failed: ${err.message || 'Network error'}`, 'error');
        } finally {
            setExportingId(null);
        }
    };

    return (
        <div className="history-manager-page">
            {/* ── 1. HEADER ───────────────────────────────────────────────────── */}
            <div className="history-page-header-bar">
                <div className="history-header-titles">
                    <h1 className="history-page-title">Research History</h1>
                    <p className="history-page-subtitle">
                        Review previous research queries and audit records.
                    </p>
                </div>
                <div className="history-header-actions">
                    <button
                        type="button"
                        className="btn-history-clear"
                        onClick={() => setIsConfirmClearOpen(true)}
                        disabled={isLoading || isClearing || audits.length === 0}
                        title="Clear all research history"
                    >
                        <Trash2 size={13} className={isClearing ? 'spinning' : ''} />
                        <span>{isClearing ? 'Clearing...' : 'Clear History'}</span>
                    </button>
                    <button
                        type="button"
                        className="btn-history-refresh"
                        onClick={loadAudits}
                        disabled={isLoading || isClearing}
                        title="Refresh audit history"
                    >
                        <RefreshCw size={13} className={isLoading ? 'spinning' : ''} />
                        <span>Refresh</span>
                    </button>
                </div>
            </div>

            {/* ── 2. TOOLBAR & SEARCH ─────────────────────────────────────────── */}
            <div className="history-manager-toolbar">
                <div className="history-search-box">
                    <Search size={15} className="history-search-icon" />
                    <input
                        type="text"
                        className="history-search-input"
                        placeholder="Search research queries, documents, or audit IDs..."
                        value={searchTerm}
                        onChange={(e) => setSearchTerm(e.target.value)}
                    />
                    {searchTerm && (
                        <button
                            type="button"
                            className="history-search-clear-btn"
                            onClick={() => setSearchTerm('')}
                            title="Clear search"
                        >
                            <X size={14} />
                        </button>
                    )}
                </div>
                <div className="history-stats-pill">
                    <span>{filteredAudits.length} of {audits.length} recorded</span>
                </div>
            </div>

            {/* ── 3. STATES & CONTENT ─────────────────────────────────────────── */}
            {isLoading ? (
                <div className="history-loading-container">
                    <LoadingState label="Loading research audit records..." />
                </div>
            ) : error ? (
                <ErrorState
                    title="Audit History Unavailable"
                    message={error}
                    onRetry={loadAudits}
                />
            ) : audits.length === 0 ? (
                <EmptyState
                    title="No Research Audits"
                    message="Execute a research query in the Research workspace to generate verifiable audit trails."
                    actionLabel="Go to Research"
                    onAction={() => navigate('/')}
                />
            ) : filteredAudits.length === 0 ? (
                <div className="history-empty-search">
                    <Search size={24} className="text-tertiary" />
                    <h4>No matching audits</h4>
                    <p>No queries match "{searchTerm}". Try refining your search query.</p>
                    <button
                        type="button"
                        className="btn-clear-filter"
                        onClick={() => setSearchTerm('')}
                    >
                        Clear Search
                    </button>
                </div>
            ) : (
                <div className="history-table-card">
                    {/* DESKTOP TABLE */}
                    <div className="history-table-container">
                        <table className="history-library-table">
                            <thead>
                                <tr>
                                    <th className="col-query">Query</th>
                                    <th className="col-docs">Documents</th>
                                    <th className="col-time">Timestamp</th>
                                    <th className="col-verif">Verification</th>
                                    <th className="col-conf">Conflicts</th>
                                    <th className="col-id">Audit ID</th>
                                    <th className="col-actions text-right">Actions</th>
                                </tr>
                            </thead>
                            <tbody>
                                {filteredAudits.map((item) => {
                                    const isVerified = item.verification_status === 'VERIFIED';
                                    const isPartial = item.verification_status === 'PARTIAL';
                                    const isInsufficient = item.verification_status === 'INSUFFICIENT_EVIDENCE';
                                    const hasConflicts = item.has_conflicts || item.conflict_status?.includes('DETECTED');
                                    const docsList = item.documents && item.documents.length > 0 ? item.documents : ['Corpus'];

                                    return (
                                        <tr key={item.audit_id || item._id} className="history-row">
                                            {/* 1. QUERY */}
                                            <td className="col-query">
                                                <button
                                                    type="button"
                                                    className="query-link-btn"
                                                    onClick={() => handleReopen(item)}
                                                    disabled={Boolean(reopeningId)}
                                                    title={`Reopen audit: "${item.query}"`}
                                                >
                                                    {item.query}
                                                </button>
                                            </td>

                                            {/* 2. DOCUMENTS */}
                                            <td className="col-docs">
                                                <div className="history-doc-pills">
                                                    {docsList.map((doc, idx) => (
                                                        <span key={idx} className="history-doc-badge" title={doc}>
                                                            <FileText size={10} />
                                                            <span>{doc}</span>
                                                        </span>
                                                    ))}
                                                </div>
                                            </td>

                                            {/* 3. TIMESTAMP */}
                                            <td className="col-time">
                                                <span className="history-time-text">
                                                    <Clock size={11} />
                                                    <span>{item.timestamp || item.created_at || 'Recorded'}</span>
                                                </span>
                                            </td>

                                            {/* 4. VERIFICATION STATUS */}
                                            <td className="col-verif">
                                                <span className={`badge-status ${isVerified ? 'badge-status-ready' : isInsufficient ? 'badge-status-insufficient' : isPartial ? 'badge-status-pending' : 'badge-status-failed'}`}>
                                                    <ShieldCheck size={11} />
                                                    <span>{item.verification_status || 'VERIFIED'}</span>
                                                </span>
                                            </td>

                                            {/* 5. CONFLICT STATUS */}
                                            <td className="col-conf">
                                                <span className={`badge-status ${hasConflicts ? 'badge-status-conflict' : 'badge-status-ready'}`}>
                                                    <Scale size={11} />
                                                    <span>{hasConflicts ? 'CONFLICT DETECTED' : 'NO CONFLICTS'}</span>
                                                </span>
                                            </td>

                                            {/* 6. AUDIT ID */}
                                            <td className="col-id">
                                                <code className="history-audit-code" title={item.audit_id}>
                                                    {item.audit_id}
                                                </code>
                                            </td>

                                            {/* 7. ACTIONS */}
                                            <td className="col-actions text-right">
                                                <div className="history-row-actions">
                                                    <button
                                                        type="button"
                                                        className="btn-history-reopen"
                                                        onClick={() => handleReopen(item)}
                                                        disabled={Boolean(reopeningId)}
                                                        title="Restore and inspect audit results in Research workspace"
                                                    >
                                                        {reopeningId === item.audit_id ? (
                                                            <>
                                                                <RefreshCw size={12} className="animate-spin" />
                                                                <span>Opening...</span>
                                                            </>
                                                        ) : (
                                                            <>
                                                                <span>Reopen</span>
                                                                <ArrowUpRight size={12} />
                                                            </>
                                                        )}
                                                    </button>
                                                    <div className="history-export-btn-group">
                                                        <button
                                                            type="button"
                                                            className="btn-export-sm"
                                                            onClick={(e) => handleExport(e, item.audit_id, 'json')}
                                                            disabled={exportingId === `${item.audit_id}-json`}
                                                            title="Export audit as JSON"
                                                        >
                                                            JSON
                                                        </button>
                                                        <button
                                                            type="button"
                                                            className="btn-export-sm"
                                                            onClick={(e) => handleExport(e, item.audit_id, 'markdown')}
                                                            disabled={exportingId === `${item.audit_id}-markdown`}
                                                            title="Export audit as Markdown"
                                                        >
                                                            MD
                                                        </button>
                                                    </div>
                                                </div>
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>

                    {/* MOBILE STACKED CARDS (< 768px) */}
                    <div className="history-mobile-stack">
                        {filteredAudits.map((item) => {
                            const isVerified = item.verification_status === 'VERIFIED';
                            const isInsufficient = item.verification_status === 'INSUFFICIENT_EVIDENCE';
                            const isPartial = item.verification_status === 'PARTIAL';
                            const hasConflicts = item.has_conflicts || item.conflict_status?.includes('DETECTED');
                            const docsList = item.documents && item.documents.length > 0 ? item.documents : ['Corpus'];

                            return (
                                <div key={item.audit_id || item._id} className="history-mobile-card">
                                    <div className="mobile-card-top-row">
                                        <code className="history-audit-code">{item.audit_id}</code>
                                        <span className="history-time-text">
                                            <Clock size={11} />
                                            <span>{item.timestamp || 'Recorded'}</span>
                                        </span>
                                    </div>
                                    <button
                                        type="button"
                                        className="mobile-query-btn"
                                        onClick={() => handleReopen(item)}
                                        disabled={Boolean(reopeningId)}
                                    >
                                        {item.query}
                                    </button>
                                    <div className="mobile-badges-row">
                                        <span className={`badge-status ${isVerified ? 'badge-status-ready' : isInsufficient ? 'badge-status-insufficient' : isPartial ? 'badge-status-pending' : 'badge-status-failed'}`}>
                                            <ShieldCheck size={11} />
                                            <span>{item.verification_status || 'VERIFIED'}</span>
                                        </span>
                                        <span className={`badge-status ${hasConflicts ? 'badge-status-conflict' : 'badge-status-ready'}`}>
                                            <Scale size={11} />
                                            <span>{hasConflicts ? 'CONFLICT DETECTED' : 'NO CONFLICTS'}</span>
                                        </span>
                                    </div>
                                    <div className="mobile-docs-list">
                                        {docsList.map((doc, idx) => (
                                            <span key={idx} className="history-doc-badge">
                                                <FileText size={10} />
                                                <span>{doc}</span>
                                            </span>
                                        ))}
                                    </div>
                                    <div className="mobile-card-actions">
                                        <button
                                            type="button"
                                            className="btn-history-reopen mobile"
                                            onClick={() => handleReopen(item)}
                                            disabled={Boolean(reopeningId)}
                                        >
                                            {reopeningId === item.audit_id ? (
                                                <>
                                                    <RefreshCw size={13} className="animate-spin" />
                                                    <span>Opening...</span>
                                                </>
                                            ) : (
                                                <>
                                                    <span>Reopen in Research</span>
                                                    <ArrowUpRight size={13} />
                                                </>
                                            )}
                                        </button>

                                        <div className="history-export-btn-group">
                                            <button
                                                type="button"
                                                className="btn-export-sm"
                                                onClick={(e) => handleExport(e, item.audit_id, 'json')}
                                            >
                                                JSON
                                            </button>
                                            <button
                                                type="button"
                                                className="btn-export-sm"
                                                onClick={(e) => handleExport(e, item.audit_id, 'markdown')}
                                            >
                                                MD
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}

            <ConfirmDialog
                isOpen={isConfirmClearOpen}
                title="Clear all research history?"
                message="This will permanently remove all saved research audit records."
                confirmLabel={isClearing ? "Clearing..." : "Clear History"}
                cancelLabel="Cancel"
                isDestructive={true}
                onConfirm={handleClearHistory}
                onCancel={() => !isClearing && setIsConfirmClearOpen(false)}
            />
        </div>
    );
}
