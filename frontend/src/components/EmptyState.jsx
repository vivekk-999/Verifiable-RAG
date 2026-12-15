import React from 'react';
import { Inbox } from 'lucide-react';

export default function EmptyState({
    icon: Icon = Inbox,
    title = "No data found",
    description = "No records match the current criteria.",
    message,
    actionLabel = null,
    onAction = null,
    className = ""
}) {
    const descText = message || description;
    return (
        <div className={`global-empty-state ${className}`} role="status">
            <div className="empty-icon-wrap" aria-hidden="true">
                <Icon size={32} />
            </div>
            <h3 className="empty-title">{title}</h3>
            <p className="empty-description">{descText}</p>
            {actionLabel && onAction && (
                <button
                    type="button"
                    className="btn-primary empty-action-btn"
                    onClick={onAction}
                >
                    {actionLabel}
                </button>
            )}
        </div>
    );
}
