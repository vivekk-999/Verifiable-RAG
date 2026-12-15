import React, { useEffect } from 'react';
import { AlertTriangle, X } from 'lucide-react';

export default function ConfirmDialog({
    isOpen,
    title = "Confirm Action",
    message = "Are you sure you want to proceed? This action cannot be undone.",
    confirmLabel = "Confirm",
    cancelLabel = "Cancel",
    isDestructive = false,
    onConfirm,
    onCancel
}) {
    useEffect(() => {
        if (!isOpen) return;
        const handleKeyDown = (e) => {
            if (e.key === 'Escape') onCancel?.();
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [isOpen, onCancel]);

    if (!isOpen) return null;

    return (
        <div className="modal-backdrop" onClick={onCancel} role="presentation">
            <div
                className="confirm-dialog-card"
                role="dialog"
                aria-modal="true"
                aria-labelledby="confirm-dialog-title"
                onClick={(e) => e.stopPropagation()}
            >
                <div className="confirm-dialog-header">
                    <div className="confirm-dialog-title-row">
                        {isDestructive && (
                            <span className="confirm-dialog-icon text-danger" aria-hidden="true">
                                <AlertTriangle size={18} />
                            </span>
                        )}
                        <h3 id="confirm-dialog-title" className="confirm-dialog-title">
                            {title}
                        </h3>
                    </div>
                    <button
                        type="button"
                        className="btn-icon confirm-dialog-close"
                        onClick={onCancel}
                        aria-label="Close dialog"
                    >
                        <X size={16} />
                    </button>
                </div>

                <div className="confirm-dialog-body">
                    <p className="confirm-dialog-message">{message}</p>
                </div>

                <div className="confirm-dialog-footer">
                    <button
                        type="button"
                        className="btn-secondary"
                        onClick={onCancel}
                    >
                        {cancelLabel}
                    </button>
                    <button
                        type="button"
                        className={isDestructive ? "btn-danger" : "btn-primary"}
                        onClick={onConfirm}
                    >
                        {confirmLabel}
                    </button>
                </div>
            </div>
        </div>
    );
}
