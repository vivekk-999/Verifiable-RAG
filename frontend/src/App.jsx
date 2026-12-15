import React, { useCallback, useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import AppHeader from './components/AppHeader';
import Sidebar from './components/Sidebar';
import PageContainer from './components/PageContainer';
import ToastNotification from './components/ToastNotification';
import UploadModal from './components/UploadModal';

// Active Functional Views
import ResearchWorkspace from './components/ResearchWorkspace';
import DocumentsView from './components/DocumentsView';
import HistoryView from './components/HistoryView';
import SettingsView from './components/SettingsView';

import { fetchFiles, fetchHistory, fetchSystemStatus } from './api';
import './App.css';
import './shell.css';

function readStoredValue(key, fallback = null) {
    if (typeof window === 'undefined') return fallback;
    try {
        const val = window.localStorage.getItem(key);
        return val ? JSON.parse(val) : fallback;
    } catch {
        return fallback;
    }
}

function AppShell() {
    // ─── Data State ──────────────────────────────────────────────────────────
    const [files, setFiles] = useState([]);
    const [history, setHistory] = useState([]);
    const [systemReady, setSystemReady] = useState(true);
    const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
    const [toast, setToast] = useState(null); // { id, message, type }

    // ─── Theme State ─────────────────────────────────────────────────────────
    const [themeMode, setThemeMode] = useState(() => readStoredValue('rag_theme_mode', 'dark'));
    const [isDarkMode, setIsDarkMode] = useState(() => {
        const stored = readStoredValue('rag_theme_mode', 'dark');
        return stored !== 'light';
    });

    // ─── Responsive & Sidebar State ──────────────────────────────────────────
    const [viewportWidth, setViewportWidth] = useState(() =>
        typeof window !== 'undefined' ? window.innerWidth : 1280
    );
    const isMobile = viewportWidth < 768;
    const [isMobileDrawerOpen, setIsMobileDrawerOpen] = useState(false);

    const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(() => {
        const stored = readStoredValue('rag_sidebar_collapsed', null);
        if (stored !== null) return stored;
        // Default collapse for tablet (768 - 1023px)
        if (typeof window !== 'undefined') {
            return window.innerWidth >= 768 && window.innerWidth < 1024;
        }
        return false;
    });

    // Track viewport resize for responsive shell adaptations
    useEffect(() => {
        const handleResize = () => {
            const w = window.innerWidth;
            setViewportWidth(w);
            if (w >= 768 && isMobileDrawerOpen) {
                setIsMobileDrawerOpen(false);
            }
        };
        window.addEventListener('resize', handleResize);
        return () => window.removeEventListener('resize', handleResize);
    }, [isMobileDrawerOpen]);

    // Handle Escape key to close mobile drawer
    useEffect(() => {
        if (!isMobileDrawerOpen) return;
        const handleKeyDown = (e) => {
            if (e.key === 'Escape') {
                setIsMobileDrawerOpen(false);
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [isMobileDrawerOpen]);

    // Persist sidebar collapsed state for desktop
    const handleToggleCollapse = useCallback(() => {
        setIsSidebarCollapsed((prev) => {
            const next = !prev;
            try {
                window.localStorage.setItem('rag_sidebar_collapsed', JSON.stringify(next));
            } catch {}
            return next;
        });
    }, []);

    // Theme Management
    const toggleTheme = useCallback(() => {
        setThemeMode((prev) => (prev === 'dark' ? 'light' : 'dark'));
    }, []);

    useEffect(() => {
        const dark = themeMode === 'dark';
        setIsDarkMode(dark);
        if (typeof document !== 'undefined') {
            document.body.classList.toggle('dark', dark);
            document.documentElement.classList.toggle('dark', dark);
            document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
        }
        try {
            window.localStorage.setItem('rag_theme_mode', JSON.stringify(themeMode));
        } catch {}
    }, [themeMode]);

    // Toast Notification System
    const showToast = useCallback((msg, type = 'success') => {
        const text = typeof msg === 'string' ? msg : (msg?.message || msg?.text || 'Notification');
        const toastType = (typeof msg === 'object' && msg?.type) ? msg.type : type;
        setToast({ id: Date.now(), message: text, type: toastType });
    }, []);

    useEffect(() => {
        if (!toast) return;
        const timer = setTimeout(() => {
            setToast((curr) => (curr?.id === toast.id ? null : curr));
        }, 3500);
        return () => clearTimeout(timer);
    }, [toast]);

    // Core Data Loader
    const loadData = useCallback(async () => {
        try {
            const [filesData, historyData, statusData] = await Promise.all([
                fetchFiles().catch(() => ({ files: [] })),
                fetchHistory().catch(() => ({ history: [] })),
                fetchSystemStatus().catch(() => ({ status: 'ready' }))
            ]);
            setFiles(filesData.files || []);
            setHistory(historyData.history || []);
            setSystemReady(statusData?.status !== 'error');
            return filesData.files || [];
        } catch (err) {
            console.error('Failed to load application data:', err);
            return [];
        }
    }, []);

    useEffect(() => {
        void loadData();
    }, [loadData]);

    const handleFileUploaded = useCallback(async () => {
        setIsUploadModalOpen(false);
        await loadData();
        showToast('Document uploaded and indexed successfully into corpus.', 'success');
    }, [loadData, showToast]);

    return (
        <div className="app-shell-root">
            {/* ── 1. GLOBAL FIXED APP HEADER ───────────────────────────────── */}
            <AppHeader
                systemReady={systemReady}
                isDarkMode={isDarkMode}
                onThemeToggle={toggleTheme}
                onOpenMobileDrawer={() => setIsMobileDrawerOpen(true)}
            />

            {/* ── 2. GLOBAL SHELL MAIN BODY ─────────────────────────────────── */}
            <div className="app-main-body">
                {/* ── SIDEBAR (DESKTOP & MOBILE DRAWER) ──────────────────────── */}
                <Sidebar
                    files={files}
                    isCollapsed={isSidebarCollapsed}
                    onToggleCollapse={handleToggleCollapse}
                    isMobile={isMobile}
                    isMobileDrawerOpen={isMobileDrawerOpen}
                    onCloseMobileDrawer={() => setIsMobileDrawerOpen(false)}
                    systemReady={systemReady}
                    isDarkMode={isDarkMode}
                    onThemeToggle={toggleTheme}
                />

                {/* ── 3. CONTENT AREA (UNBOUNDED SCROLL BOUNDARY) ────────────── */}
                <main className="content-area" role="main">
                    <Routes>
                        {/* 1. RESEARCH WORKSPACE */}
                        <Route
                            path="/"
                            element={
                                <PageContainer id="research-page">
                                    <ResearchWorkspace
                                        files={files}
                                        onOpenUpload={() => setIsUploadModalOpen(true)}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />
                        <Route
                            path="/research"
                            element={
                                <PageContainer id="research-page">
                                    <ResearchWorkspace
                                        files={files}
                                        onOpenUpload={() => setIsUploadModalOpen(true)}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />

                        {/* 2. DOCUMENTS LIBRARY & DEEP-LINKS */}
                        <Route
                            path="/documents"
                            element={
                                <PageContainer id="documents-page">
                                    <DocumentsView
                                        files={files}
                                        onFilesChange={loadData}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />
                        <Route
                            path="/documents/:documentId"
                            element={
                                <PageContainer id="documents-page">
                                    <DocumentsView
                                        files={files}
                                        onFilesChange={loadData}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />
                        <Route
                            path="/documents/:documentId/page/:pageNumber"
                            element={
                                <PageContainer id="documents-page">
                                    <DocumentsView
                                        files={files}
                                        onFilesChange={loadData}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />

                        {/* 3. AUDIT HISTORY */}
                        <Route
                            path="/history"
                            element={
                                <PageContainer id="history-page">
                                    <HistoryView
                                        history={history}
                                        onClearHistory={loadData}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />

                        {/* 4. SYSTEM HEALTH & DIAGNOSTICS */}
                        <Route
                            path="/system"
                            element={
                                <PageContainer id="system-page">
                                    <SettingsView
                                        themeMode={themeMode}
                                        setThemeMode={setThemeMode}
                                        isDarkMode={isDarkMode}
                                        setIsDarkMode={setIsDarkMode}
                                        files={files}
                                        onFilesChange={loadData}
                                        showToast={showToast}
                                    />
                                </PageContainer>
                            }
                        />
                        <Route path="/settings" element={<Navigate to="/system" replace />} />
                        <Route path="/diagnostics" element={<Navigate to="/system" replace />} />

                        {/* WILDCARD FALLBACK */}
                        <Route path="*" element={<Navigate to="/" replace />} />
                    </Routes>
                </main>
            </div>

            {/* ── 4. GLOBAL INGESTION UPLOAD MODAL ──────────────────────────── */}
            <UploadModal
                isOpen={isUploadModalOpen}
                onClose={() => setIsUploadModalOpen(false)}
                onUploadSuccess={handleFileUploaded}
            />

            {/* ── 5. GLOBAL TOAST NOTIFICATION ──────────────────────────────── */}
            <ToastNotification
                toast={toast}
                onClose={() => setToast(null)}
            />
        </div>
    );
}

export default function App() {
    return (
        <BrowserRouter>
            <AppShell />
        </BrowserRouter>
    );
}
