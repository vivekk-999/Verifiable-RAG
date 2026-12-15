import React from 'react';
import { Loader2 } from 'lucide-react';

export default function LoadingState({
    message = "Loading...",
    subtext = null,
    minHeight = "240px",
    className = ""
}) {
    return (
        <div
            className={`global-loading-state ${className}`}
            style={{ minHeight }}
            role="status"
            aria-live="polite"
        >
            <div className="loading-spinner-wrap">
                <Loader2 size={24} className="animate-spin text-accent" />
            </div>
            <p className="loading-message">{message}</p>
            {subtext && <span className="loading-subtext">{subtext}</span>}
        </div>
    );
}
