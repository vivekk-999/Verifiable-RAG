import React from 'react';
import { CheckCircle2, AlertTriangle, AlertCircle, Info, X } from 'lucide-react';

export default function ToastNotification({ toast, onClose }) {
    if (!toast) return null;

    const type = toast.type || 'info';

    const getIcon = () => {
        switch (type) {
            case 'success':
                return <CheckCircle2 size={16} className="toast-type-icon text-success" />;
            case 'error':
                return <AlertCircle size={16} className="toast-type-icon text-danger" />;
            case 'warning':
                return <AlertTriangle size={16} className="toast-type-icon text-warning" />;
            default:
                return <Info size={16} className="toast-type-icon text-accent" />;
        }
    };

    return (
        <div className="global-toast-container" role="status" aria-live="polite">
            <div className={`toast-card toast-${type}`}>
                <span className="toast-icon-box">{getIcon()}</span>
                <span className="toast-message-text">{toast.message}</span>
                <button
                    type="button"
                    className="toast-dismiss-btn"
                    onClick={onClose}
                    aria-label="Close notification"
                >
                    <X size={14} />
                </button>
            </div>
        </div>
    );
}
