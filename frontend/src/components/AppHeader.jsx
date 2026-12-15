import React from 'react';
import { Cpu, Menu, Sun, Moon } from 'lucide-react';

export default function AppHeader({
    systemReady = true,
    isDarkMode = true,
    onThemeToggle,
    onOpenMobileDrawer
}) {
    return (
        <header className="app-header" role="banner">
            <div className="header-left">
                {/* Mobile Hamburger Button */}
                <button
                    type="button"
                    className="mobile-hamburger-btn"
                    onClick={onOpenMobileDrawer}
                    aria-label="Open navigation drawer"
                    title="Open navigation"
                >
                    <Menu size={18} />
                </button>

                {/* Brand Pill */}
                <div className="brand-pill" title="Verifiable RAG Architecture">
                    <Cpu size={15} className="brand-pill-icon" />
                    <span className="brand-pill-title">VERIFIABLE RAG</span>
                </div>

                <span className="header-divider" aria-hidden="true">|</span>

                {/* Subtitle */}
                <span className="header-subtitle" title="Page-Aware Evidence Tracing & Cross-Document Conflict Detection">
                    Page-Aware Evidence Tracing &amp; Cross-Document Conflict Detection
                </span>
            </div>

            <div className="header-right">
                {/* Real System Readiness Indicator */}
                <div
                    className={`system-status-pill ${systemReady ? 'online' : 'degraded'}`}
                    title={systemReady ? "Backend & RAG vector store online" : "System degraded or disconnected"}
                >
                    <span className={`status-dot ${systemReady ? 'online' : 'degraded'}`} aria-hidden="true" />
                    <span className="status-label">{systemReady ? 'System Online' : 'System Degraded'}</span>
                </div>

                {/* Theme Toggle */}
                {onThemeToggle && (
                    <button
                        type="button"
                        className="header-theme-btn"
                        onClick={onThemeToggle}
                        title={isDarkMode ? "Switch to light theme" : "Switch to dark theme"}
                        aria-label="Toggle theme"
                    >
                        {isDarkMode ? <Sun size={15} /> : <Moon size={15} />}
                    </button>
                )}
            </div>
        </header>
    );
}
