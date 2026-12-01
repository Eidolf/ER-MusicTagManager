import React, { useState } from 'react';
import { LibraryHealthIssue } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface LibraryHealthModalProps {
    results: LibraryHealthIssue[];
    onClose: () => void;
    onFixFolder: (path: string) => void;
}

export const LibraryHealthModal: React.FC<LibraryHealthModalProps> = ({
    results,
    onClose,
    onFixFolder,
}) => {
    const [expanded, setExpanded] = useState<Set<string>>(new Set());

    const toggleExpand = (path: string) => {
        const next = new Set(expanded);
        if (next.has(path)) next.delete(path);
        else next.add(path);
        setExpanded(next);
    };

    const displayResults = [...results].sort((a, b) => {
        const aIssue = a.missing_cover || a.missing_mbid ? 1 : 0;
        const bIssue = b.missing_cover || b.missing_mbid ? 1 : 0;
        if (aIssue !== bIssue) return bIssue - aIssue;
        return a.folder_path.localeCompare(b.folder_path);
    });

    const issuesCount = results.filter((r) => r.missing_cover || r.missing_mbid).length;

    return (
        <AccessibleModal
            title={
                <span className="flex items-center gap-2">
                    <span>Library Health Check</span>
                    <span className="bg-surface-elevated text-fg text-xs px-2 py-0.5 rounded-full border border-border">
                        {results.length} Folders
                    </span>
                    {issuesCount > 0 && (
                        <span className="bg-danger/15 text-danger text-xs px-2 py-0.5 rounded-full border border-danger/40">
                            {issuesCount} Issues
                        </span>
                    )}
                </span>
            }
            onClose={onClose}
            maxWidthClass="max-w-5xl"
            zIndexClass="z-[70]"
        >
            {results.length === 0 ? (
                <div className="text-center py-12 text-fg-muted">
                    No audio folders found in the scanned directory.
                </div>
            ) : (
                <div className="space-y-2">
                    <div className="grid grid-cols-12 gap-4 font-bold text-fg-muted px-2 text-xs uppercase sticky top-0 bg-surface py-2 border-b border-border z-10">
                        <div className="col-span-7">Folder Path</div>
                        <div className="col-span-2 text-center">Tracks</div>
                        <div className="col-span-2 text-center">Status</div>
                        <div className="col-span-1 text-right">Action</div>
                    </div>
                    {displayResults.map((issue) => {
                        const isExpanded = expanded.has(issue.folder_path);
                        return (
                            <div
                                key={issue.folder_path}
                                className="bg-surface-elevated/60 rounded border border-border overflow-hidden"
                            >
                                <div className="grid grid-cols-12 gap-4 p-3 items-center">
                                    <button
                                        type="button"
                                        onClick={() => toggleExpand(issue.folder_path)}
                                        aria-expanded={isExpanded}
                                        className="col-span-7 text-left font-mono text-xs text-fg truncate hover:underline"
                                        title={issue.folder_path}
                                    >
                                        {issue.folder_path}
                                    </button>
                                    <div className="col-span-2 text-center text-fg-muted text-sm">
                                        {issue.track_count}
                                    </div>
                                    <div className="col-span-2 flex justify-center gap-1">
                                        {issue.missing_mbid && (
                                            <span className="bg-danger/15 text-danger text-[10px] px-2 py-0.5 rounded border border-danger/40 font-bold">
                                                NO MBID
                                            </span>
                                        )}
                                        {issue.missing_cover && (
                                            <span className="bg-warning/15 text-warning text-[10px] px-2 py-0.5 rounded border border-warning/40 font-bold">
                                                NO COVER
                                            </span>
                                        )}
                                        {!issue.missing_mbid && !issue.missing_cover && (
                                            <span className="text-success text-xs font-bold">OK</span>
                                        )}
                                    </div>
                                    <div className="col-span-1 text-right">
                                        <button
                                            type="button"
                                            onClick={() => {
                                                onClose();
                                                onFixFolder(issue.folder_path);
                                            }}
                                            className="bg-primary hover:bg-primary-hover text-on-accent text-[11px] px-2.5 py-1 rounded font-semibold"
                                        >
                                            Load
                                        </button>
                                    </div>
                                </div>
                                {isExpanded && (
                                    <div className="p-4 bg-surface border-t border-border text-sm flex flex-wrap gap-6 items-center">
                                        <div className="w-16 h-16 rounded border border-border overflow-hidden bg-surface-elevated flex items-center justify-center text-xs text-fg-muted shrink-0">
                                            {issue.cover_endpoint ? (
                                                <img
                                                    src={issue.cover_endpoint}
                                                    alt="Album cover"
                                                    className="w-full h-full object-cover"
                                                />
                                            ) : (
                                                'No Cover'
                                            )}
                                        </div>
                                        <div className="space-y-1 text-xs">
                                            <div>
                                                <span className="font-bold text-fg-muted uppercase mr-2">Cover Art:</span>
                                                <span className={issue.missing_cover ? 'text-danger' : 'text-success'}>
                                                    {issue.missing_cover ? 'Missing' : 'Found'}
                                                </span>
                                            </div>
                                            <div>
                                                <span className="font-bold text-fg-muted uppercase mr-2">MBID:</span>
                                                <span className={issue.missing_mbid ? 'text-danger font-semibold' : 'text-success font-mono'}>
                                                    {issue.missing_mbid ? 'Missing' : issue.found_mbid || 'Present'}
                                                </span>
                                            </div>
                                        </div>
                                    </div>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}
        </AccessibleModal>
    );
};
