import React from 'react';
import { NavLink } from 'react-router-dom';
import {
    Search,
    FileText,
    Clock,
    Cpu,
    ChevronsLeft,
    ChevronsRight,
    X,
    Database,
    Moon,
    Sun
} from 'lucide-react';

export default function Sidebar({
    files = [],
    isCollapsed = false,
    onToggleCollapse,
    isMobile = false,
    isMobileDrawerOpen = false,
    onCloseMobileDrawer,
    systemReady = true,
    isDarkMode = true,
    onThemeToggle
}) {
    const navItems = [
        {
            to: '/',
            label: 'Research',
            icon: Search,
            description: 'Query & evidence tracing'
        },
        {
            to: '/documents',
            label: 'Documents',
            icon: FileText,
            count: files.length,
            description: 'Library & page viewer'
        },
        {
            to: '/history',
            label: 'History',
            icon: Clock,
            description: 'Audit records & queries'
        },
        {
            to: '/system',
            label: 'System',
            icon: Cpu,
            description: 'Health & diagnostics'
        }
    ];

    const handleNavClick = () => {
        if (isMobile && onCloseMobileDrawer) {
            onCloseMobileDrawer();
        }
    };

    const sidebarContent = (
        <div className="sidebar-inner-content">
            {/* Top Brand / Header Row */}
            <div className="sidebar-header-row">
                <div className="sidebar-brand-box">
                    <span className="sidebar-brand-icon" aria-hidden="true">
                        <Cpu size={18} />
                    </span>
                    {(!isCollapsed || isMobile) && (
                        <div className="sidebar-brand-text">
                            <span className="sidebar-brand-name">VERIFIABLE RAG</span>
                            <span className="sidebar-brand-tagline">Evidence &amp; Conflict</span>
                        </div>
                    )}
                </div>

                {/* Mobile Drawer Close Button */}
                {isMobile ? (
                    <button
                        type="button"
                        className="sidebar-close-mobile-btn"
                        onClick={onCloseMobileDrawer}
                        aria-label="Close navigation drawer"
                    >
                        <X size={18} />
                    </button>
                ) : (
                    /* Desktop Collapse Toggle Button */
                    <button
                        type="button"
                        className="sidebar-collapse-btn"
                        onClick={onToggleCollapse}
                        title={isCollapsed ? "Expand sidebar (240px)" : "Collapse sidebar (64px)"}
                        aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                    >
                        {isCollapsed ? <ChevronsRight size={16} /> : <ChevronsLeft size={16} />}
                    </button>
                )}
            </div>

            {/* Navigation Sections */}
            <div className="sidebar-nav-section">
                {(!isCollapsed || isMobile) && (
                    <span className="sidebar-section-title">RESEARCH</span>
                )}
                <nav className="sidebar-nav-list" aria-label="Research navigation">
                    <NavLink
                        to="/"
                        end
                        className={({ isActive }) =>
                            `sidebar-nav-item ${isActive ? 'active' : ''} ${isCollapsed && !isMobile ? 'collapsed-item' : ''}`
                        }
                        onClick={handleNavClick}
                        title={isCollapsed && !isMobile ? "Research — Query & evidence tracing" : undefined}
                        data-tooltip="Research"
                    >
                        <span className="nav-item-icon" aria-hidden="true">
                            <Search size={17} />
                        </span>
                        {(!isCollapsed || isMobile) && (
                            <span className="nav-item-label">Research</span>
                        )}
                    </NavLink>
                </nav>
            </div>

            <div className="sidebar-nav-section">
                {(!isCollapsed || isMobile) && (
                    <span className="sidebar-section-title">KNOWLEDGE</span>
                )}
                <nav className="sidebar-nav-list" aria-label="Knowledge navigation">
                    <NavLink
                        to="/documents"
                        className={({ isActive }) =>
                            `sidebar-nav-item ${isActive ? 'active' : ''} ${isCollapsed && !isMobile ? 'collapsed-item' : ''}`
                        }
                        onClick={handleNavClick}
                        title={isCollapsed && !isMobile ? "Documents — Library & page viewer" : undefined}
                        data-tooltip="Documents"
                    >
                        <span className="nav-item-icon" aria-hidden="true">
                            <FileText size={17} />
                        </span>
                        {(!isCollapsed || isMobile) && (
                            <>
                                <span className="nav-item-label">Documents</span>
                                {files.length > 0 && (
                                    <span className="nav-item-badge">{files.length}</span>
                                )}
                            </>
                        )}
                    </NavLink>
                </nav>
            </div>

            <div className="sidebar-nav-section">
                {(!isCollapsed || isMobile) && (
                    <span className="sidebar-section-title">AUDIT</span>
                )}
                <nav className="sidebar-nav-list" aria-label="Audit navigation">
                    <NavLink
                        to="/history"
                        className={({ isActive }) =>
                            `sidebar-nav-item ${isActive ? 'active' : ''} ${isCollapsed && !isMobile ? 'collapsed-item' : ''}`
                        }
                        onClick={handleNavClick}
                        title={isCollapsed && !isMobile ? "History — Audit records & queries" : undefined}
                        data-tooltip="History"
                    >
                        <span className="nav-item-icon" aria-hidden="true">
                            <Clock size={17} />
                        </span>
                        {(!isCollapsed || isMobile) && (
                            <span className="nav-item-label">History</span>
                        )}
                    </NavLink>
                </nav>
            </div>

            <div className="sidebar-nav-section">
                {(!isCollapsed || isMobile) && (
                    <span className="sidebar-section-title">SYSTEM</span>
                )}
                <nav className="sidebar-nav-list" aria-label="System navigation">
                    <NavLink
                        to="/system"
                        className={({ isActive }) =>
                            `sidebar-nav-item ${isActive ? 'active' : ''} ${isCollapsed && !isMobile ? 'collapsed-item' : ''}`
                        }
                        onClick={handleNavClick}
                        title={isCollapsed && !isMobile ? "System — Health & diagnostics" : undefined}
                        data-tooltip="System"
                    >
                        <span className="nav-item-icon" aria-hidden="true">
                            <Cpu size={17} />
                        </span>
                        {(!isCollapsed || isMobile) && (
                            <span className="nav-item-label">System</span>
                        )}
                    </NavLink>
                </nav>
            </div>

            {/* Corpus Summary Card (Visible when expanded) */}
            {(!isCollapsed || isMobile) && (
                <div className="sidebar-corpus-card">
                    <div className="corpus-card-header">
                        <Database size={13} className="text-secondary" aria-hidden="true" />
                        <span className="corpus-card-title">INDEXED CORPUS</span>
                    </div>
                    <div className="corpus-card-stat">
                        <span className="corpus-count-num">{files.length}</span>
                        <span className="corpus-count-label">Document{files.length === 1 ? '' : 's'} Active</span>
                    </div>
                    <div className="corpus-badges-row">
                        <span className="corpus-mini-badge">Page-Aware</span>
                        <span className="corpus-mini-badge">RRF Hybrid</span>
                    </div>
                </div>
            )}

            {/* Sidebar Bottom Bar */}
            <div className="sidebar-bottom-bar">
                <div
                    className="sidebar-status-wrap"
                    title={systemReady ? "RAG Vector Store & Engine Ready" : "System Degraded"}
                >
                    <span className={`status-indicator-dot ${systemReady ? 'online' : 'degraded'}`} aria-hidden="true" />
                    {(!isCollapsed || isMobile) && (
                        <span className="sidebar-status-text">
                            {systemReady ? 'System Ready' : 'System Degraded'}
                        </span>
                    )}
                </div>

                {onThemeToggle && (
                    <button
                        type="button"
                        className="sidebar-theme-toggle"
                        onClick={onThemeToggle}
                        title={isDarkMode ? "Switch to light theme" : "Switch to dark theme"}
                        aria-label="Toggle theme"
                    >
                        {isDarkMode ? <Sun size={15} /> : <Moon size={15} />}
                    </button>
                )}
            </div>
        </div>
    );

    // Mobile Drawer Rendering
    if (isMobile) {
        if (!isMobileDrawerOpen) return null;

        return (
            <>
                <div
                    className="mobile-drawer-backdrop"
                    onClick={onCloseMobileDrawer}
                    role="presentation"
                    aria-hidden="true"
                />
                <aside
                    className="sidebar mobile-drawer"
                    role="dialog"
                    aria-modal="true"
                    aria-label="Navigation drawer"
                >
                    {sidebarContent}
                </aside>
            </>
        );
    }

    // Desktop/Tablet Fixed Sidebar Rendering
    return (
        <aside
            className={`sidebar desktop-sidebar ${isCollapsed ? 'is-collapsed' : 'is-expanded'}`}
            role="navigation"
            aria-label="Main desktop navigation"
        >
            {sidebarContent}
        </aside>
    );
}
