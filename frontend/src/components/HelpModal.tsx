import React from 'react';
import { AccessibleModal } from './AccessibleModal';

export const HelpModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
    return (
        <AccessibleModal title="ER-MusicTagManager Guide" onClose={onClose} maxWidthClass="max-w-2xl" zIndexClass="z-[80]">
            <div className="space-y-5 text-sm">
                <section>
                    <h3 className="text-primary font-bold text-base mb-1">1. Safe Mode (Default)</h3>
                    <p className="text-fg-muted">
                        Safe Mode copies files instead of moving them, skips destination collisions, and never
                        deletes source folders. Disable it only when you want files moved directly.
                    </p>
                </section>
                <section>
                    <h3 className="text-primary font-bold text-base mb-1">2. Scan &amp; Identify (Review-First)</h3>
                    <p className="text-fg-muted">
                        Start Processing scans your library and matches albums against MusicBrainz with a
                        confidence score. Processing pauses for review before any tags or files are modified.
                    </p>
                </section>
                <section>
                    <h3 className="text-primary font-bold text-base mb-1">3. Dry-Run Preview &amp; Write</h3>
                    <p className="text-fg-muted">
                        Use <strong>Preview (Dry-Run)</strong> to inspect planned file operations and tag changes,
                        then confirm to write ID3v2.3 / FLAC / Ogg / M4A tags and organize your folders.
                    </p>
                </section>
                <section>
                    <h3 className="text-primary font-bold text-base mb-1">4. Undo Journal</h3>
                    <p className="text-fg-muted">
                        Every tag and organize run is recorded in the Undo Journal so you can roll back changes.
                    </p>
                </section>
            </div>
            <div className="mt-6 text-right">
                <button
                    type="button"
                    onClick={onClose}
                    className="bg-primary hover:bg-primary-hover text-on-accent px-5 py-2 rounded font-bold text-sm"
                >
                    Got it
                </button>
            </div>
        </AccessibleModal>
    );
};
