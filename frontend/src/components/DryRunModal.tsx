import React from 'react';
import { DryRunAlbumPlan } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface DryRunModalProps {
    plans: DryRunAlbumPlan[];
    onClose: () => void;
    onConfirmExecute: () => void;
    isProcessing: boolean;
}

export const DryRunModal: React.FC<DryRunModalProps> = ({
    plans,
    onClose,
    onConfirmExecute,
    isProcessing,
}) => {
    const totalCollisions = plans.reduce(
        (acc, p) => acc + p.files.filter((f) => f.collision).length,
        0,
    );

    return (
        <AccessibleModal title="Dry-Run Preview (Before Write & Organize)" onClose={onClose} maxWidthClass="max-w-5xl">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3 bg-surface-elevated p-3 rounded-lg border border-border text-sm">
                <div>
                    <span className="font-semibold">{plans.length}</span> matched albums ready.
                    {totalCollisions > 0 && (
                        <span className="ml-3 text-warning font-semibold">
                            {totalCollisions} destination collision(s) will be skipped.
                        </span>
                    )}
                </div>
                <div className="flex gap-2">
                    <button
                        type="button"
                        onClick={onClose}
                        className="px-4 py-1.5 rounded border border-border bg-surface hover:bg-surface-elevated text-sm font-semibold"
                    >
                        Cancel
                    </button>
                    <button
                        type="button"
                        disabled={isProcessing || plans.length === 0}
                        onClick={onConfirmExecute}
                        className="px-4 py-1.5 rounded bg-primary hover:bg-primary-hover text-on-accent text-sm font-semibold disabled:opacity-50"
                    >
                        {isProcessing ? 'Executing...' : 'Confirm & Execute'}
                    </button>
                </div>
            </div>

            <div className="space-y-4">
                {plans.map((plan) => (
                    <div key={plan.album_id} className="p-4 rounded-lg border border-border bg-surface-elevated/50">
                        <div className="flex flex-wrap justify-between items-center gap-2 mb-2">
                            <div>
                                <h3 className="font-bold text-base">
                                    {plan.artist} - {plan.album_title}
                                </h3>
                                <p className="text-xs font-mono text-fg-muted">Target: {plan.target_dir}</p>
                            </div>
                            <div className="flex gap-2 items-center text-xs">
                                <span className="px-2 py-0.5 rounded bg-surface border border-border font-semibold">
                                    {plan.safe_mode ? 'Safe Mode (Copy)' : 'Move Mode'}
                                </span>
                                <span className="px-2 py-0.5 rounded bg-surface border border-border font-mono">
                                    Confidence: {plan.confidence_score}%
                                </span>
                            </div>
                        </div>
                        {plan.extra_files_preserved.length > 0 && (
                            <p className="text-xs text-info mb-2">
                                Extra files preserved: {plan.extra_files_preserved.join(', ')}
                            </p>
                        )}
                        <div className="space-y-1 text-xs">
                            {plan.files.map((f) => (
                                <div
                                    key={f.source_path}
                                    className="flex flex-wrap justify-between gap-2 py-1 px-2 rounded bg-surface border border-border/60"
                                >
                                    <span className="font-mono">{f.filename}</span>
                                    <span
                                        className={
                                            f.collision
                                                ? 'text-warning font-semibold'
                                                : 'text-success font-semibold'
                                        }
                                    >
                                        {f.action}
                                        {f.note ? ` — ${f.note}` : ''}
                                    </span>
                                </div>
                            ))}
                        </div>
                    </div>
                ))}
            </div>
        </AccessibleModal>
    );
};
