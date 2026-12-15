import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

export default function ErrorState({
    title = "Operation Failed",
    message = "An unexpected error occurred while processing your request.",
    onRetry = null,
    retryLabel = "Retry",
    className = ""
}) {
    return (
        <div className={`global-error-state ${className}`} role="alert">
            <div className="error-icon-wrap" aria-hidden="true">
                <AlertCircle size={28} />
            </div>
            <h3 className="error-title">{title}</h3>
            <p className="error-message">{message}</p>
            {onRetry && (
                <button
                    type="button"
                    className="btn-secondary error-retry-btn"
                    onClick={onRetry}
                >
                    <RefreshCw size={14} />
                    <span>{retryLabel}</span>
                </button>
            )}
        </div>
    );
}
