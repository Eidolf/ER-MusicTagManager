import React from 'react';
import { UndoSession } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface UndoModalProps {
    sessions: UndoSession[];
    onRollback: (sessionId: string) => void;
    onClose: () => void;
    busyId: string | null;
}

export const UndoModal: React.FC<UndoModalProps> = ({ sessions, onRollback, onClose, busyId }) => {
    return (
        <AccessibleModal title="Undo Journal & Rollback" onClose={onClose} maxWidthClass="max-w-3xl">
            {sessions.length === 0 ? (
                <p className="text-fg-muted text-sm py-8 text-center">No undo sessions recorded yet.</p>
            ) : (
                <div className="space-y-3">
                    {sessions.map((s) => (
                        <div
                            key={s.session_id}
                            className="p-4 rounded-lg border border-border bg-surface-elevated/50 flex items-center justify-between gap-4"
                        >
                            <div>
                                <div className="font-bold text-sm uppercase">
                                    {s.action_type} <span className="font-mono text-xs text-fg-muted">#{s.session_id}</span>
                                </div>
                                <div className="text-xs text-fg-muted mt-1">
                                    {new Date(s.created_at).toLocaleString()} &bull; {s.tag_snapshots.length} tag snapshot(s) &bull;{' '}
                                    {s.move_records.length} file operation(s)
                                </div>
                            </div>
                            {s.rolled_back ? (
                                <span className="text-xs font-semibold px-3 py-1 rounded bg-surface border border-border text-fg-muted">
                                    Rolled Back
                                </span>
                            ) : (
                                <button
                                    type="button"
                                    disabled={busyId === s.session_id}
                                    onClick={() => onRollback(s.session_id)}
                                    className="px-3 py-1.5 rounded bg-warning text-on-accent text-xs font-bold hover:opacity-90 disabled:opacity-50"
                                >
                                    {busyId === s.session_id ? 'Restoring...' : 'Rollback'}
                                </button>
                            )}
                        </div>
                    ))}
                </div>
            )}
        </AccessibleModal>
    );
};
