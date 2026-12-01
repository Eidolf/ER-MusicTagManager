import React, { useEffect, useId } from 'react';

interface AccessibleModalProps {
    title: React.ReactNode;
    onClose: () => void;
    maxWidthClass?: string;
    zIndexClass?: string;
    children: React.ReactNode;
}

export const AccessibleModal: React.FC<AccessibleModalProps> = ({
    title,
    onClose,
    maxWidthClass = 'max-w-5xl',
    zIndexClass = 'z-50',
    children,
}) => {
    const titleId = useId();

    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                onClose();
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [onClose]);

    return (
        <div
            className={`fixed inset-0 bg-black/75 flex items-center justify-center ${zIndexClass} p-4 md:p-8`}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            onClick={onClose}
        >
            <div
                className={`bg-surface text-fg rounded-xl p-6 ${maxWidthClass} w-full max-h-[90vh] flex flex-col border border-border shadow-2xl`}
                onClick={(e) => e.stopPropagation()}
            >
                <div className="flex justify-between items-center mb-4 border-b border-border pb-3 shrink-0">
                    <h2 id={titleId} className="text-xl font-bold text-primary">
                        {title}
                    </h2>
                    <button
                        type="button"
                        onClick={onClose}
                        aria-label="Close modal"
                        className="text-fg-muted hover:text-fg text-2xl leading-none px-2 py-1 rounded"
                    >
                        &times;
                    </button>
                </div>
                <div className="flex-1 overflow-y-auto">{children}</div>
            </div>
        </div>
    );
};
