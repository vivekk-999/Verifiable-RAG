import React from 'react';

/**
 * PageContainer establishes an independent vertical scrolling boundary
 * for every route without leaking overflow to the viewport or clipping children.
 */
export default function PageContainer({ children, className = '', id }) {
    return (
        <div className={`page-container ${className}`} id={id}>
            {children}
        </div>
    );
}
