import React from 'react';
import { MusicFile } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface MetadataDiffModalProps {
    file: MusicFile;
    original?: MusicFile;
    onClose: () => void;
}

export const MetadataDiffModal: React.FC<MetadataDiffModalProps> = ({ file, original, onClose }) => {
    const allKeys = new Set<string>(['title', 'artist', 'album', 'year', 'track_number', 'disc_number']);
    if (file.extended_tags) {
        Object.keys(file.extended_tags).forEach((k) => allKeys.add(k));
    }

    return (
        <AccessibleModal
            title={
                <span>
                    Metadata Changes: <span className="font-mono text-sm text-fg-muted">{file.filename}</span>
                </span>
            }
            onClose={onClose}
            maxWidthClass="max-w-4xl"
            zIndexClass="z-[60]"
        >
            <div className="grid grid-cols-3 gap-4 font-bold text-fg-muted mb-2 px-2 text-xs uppercase">
                <div>Field</div>
                <div>Original (Scan)</div>
                <div>New (Tag)</div>
            </div>
            <div className="space-y-1">
                {Array.from(allKeys)
                    .sort()
                    .map((key) => {
                        const origRecord = original as unknown as Record<string, unknown> | undefined;
                        const fileRecord = file as unknown as Record<string, unknown>;
                        const origVal = origRecord ? (origRecord[key] ?? original?.extended_tags?.[key] ?? '-') : '-';
                        const newVal = fileRecord[key] ?? file.extended_tags?.[key] ?? '-';
                        const isDifferent = String(origVal) !== String(newVal);

                        return (
                            <div
                                key={key}
                                className={`grid grid-cols-3 gap-4 px-2 py-2 rounded ${isDifferent ? 'bg-surface-elevated' : ''}`}
                            >
                                <div className="text-fg-muted font-mono text-xs uppercase">{key}</div>
                                <div className="text-fg-muted text-sm truncate" title={String(origVal)}>
                                    {String(origVal)}
                                </div>
                                <div
                                    className={`text-sm truncate font-medium ${isDifferent ? 'text-success' : 'text-fg-muted'}`}
                                    title={String(newVal)}
                                >
                                    {String(newVal)}
                                </div>
                            </div>
                        );
                    })}
            </div>
        </AccessibleModal>
    );
};
