import React, { useState } from 'react';
import { Album, MusicFile } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface DetailsModalProps {
    title: string;
    data: Album[];
    onClose: () => void;
    type: string;
    onDiff?: (file: MusicFile) => void;
    onManualIdentify?: (album: Album) => void;
    onWrite?: (album: Album) => void;
    onUpdateCover?: (albumId: string, url: string) => void;
}

export const DetailsModal: React.FC<DetailsModalProps> = ({
    title,
    data,
    onClose,
    type,
    onDiff,
    onManualIdentify,
    onWrite,
    onUpdateCover,
}) => {
    const [expandedAlbumId, setExpandedAlbumId] = useState<string | null>(null);
    const [editingCoverId, setEditingCoverId] = useState<string | null>(null);
    const [coverUrlInput, setCoverUrlInput] = useState('');
    const [filterText, setFilterText] = useState('');

    const filtered = filterText.trim()
        ? data.filter(
              (a) =>
                  a.title.toLowerCase().includes(filterText.toLowerCase()) ||
                  a.artist.toLowerCase().includes(filterText.toLowerCase()),
          )
        : data;

    return (
        <AccessibleModal title={title} onClose={onClose} maxWidthClass="max-w-6xl">
            {data.length > 0 && (
                <div className="mb-4">
                    <label htmlFor="details-filter" className="sr-only">
                        Filter albums
                    </label>
                    <input
                        id="details-filter"
                        type="search"
                        value={filterText}
                        onChange={(e) => setFilterText(e.target.value)}
                        placeholder="Filter by artist or album..."
                        className="w-full md:w-80 bg-surface-elevated border border-border rounded px-3 py-1.5 text-sm text-fg"
                    />
                </div>
            )}

            {filtered.length === 0 ? (
                <p className="text-fg-muted text-sm py-8 text-center">No matching albums available.</p>
            ) : (
                <div className="space-y-4">
                    {filtered.map((album) => {
                        const coverSrc = album.cover_override_url || album.cover_art_url;
                        const confidence = album.confidence_score ?? 0;

                        return (
                            <div
                                key={album.id}
                                className="p-4 rounded-lg border border-border bg-surface-elevated/40 flex flex-col gap-3"
                            >
                                <div className="flex flex-wrap gap-4">
                                    <div className="w-24 h-24 shrink-0 bg-surface-elevated rounded border border-border overflow-hidden relative flex items-center justify-center text-xs text-fg-muted">
                                        {coverSrc ? (
                                            <img src={coverSrc} alt={`${album.title} cover`} className="w-full h-full object-cover" />
                                        ) : (
                                            <span>No Cover</span>
                                        )}
                                        {onUpdateCover && editingCoverId !== album.id && (
                                            <button
                                                type="button"
                                                onClick={() => {
                                                    setCoverUrlInput(album.cover_override_url || '');
                                                    setEditingCoverId(album.id);
                                                }}
                                                className="absolute bottom-1 right-1 bg-surface/90 text-fg text-[10px] px-1.5 py-0.5 rounded border border-border font-semibold"
                                            >
                                                Edit
                                            </button>
                                        )}
                                        {editingCoverId === album.id && (
                                            <div className="absolute inset-0 bg-surface p-1.5 flex flex-col justify-between z-10">
                                                <input
                                                    type="url"
                                                    value={coverUrlInput}
                                                    onChange={(e) => setCoverUrlInput(e.target.value)}
                                                    placeholder="Image URL..."
                                                    aria-label="Cover image URL"
                                                    className="w-full text-[11px] p-1 bg-surface-elevated border border-border rounded text-fg"
                                                />
                                                <div className="flex gap-1">
                                                    <button
                                                        type="button"
                                                        onClick={() => setEditingCoverId(null)}
                                                        className="flex-1 bg-surface-elevated text-[10px] py-0.5 rounded border border-border"
                                                    >
                                                        Cancel
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            if (coverUrlInput.trim() && onUpdateCover) {
                                                                onUpdateCover(album.id, coverUrlInput.trim());
                                                            }
                                                            setEditingCoverId(null);
                                                        }}
                                                        className="flex-1 bg-primary text-on-accent text-[10px] py-0.5 rounded font-semibold"
                                                    >
                                                        Save
                                                    </button>
                                                </div>
                                            </div>
                                        )}
                                    </div>

                                    <div className="flex-1 min-w-[220px]">
                                        <div className="flex flex-wrap justify-between items-start gap-2">
                                            <div>
                                                <h3 className="font-bold text-lg">
                                                    {album.artist} - {album.title}{' '}
                                                    {album.year ? `(${album.year})` : ''}
                                                </h3>
                                                <p className="text-xs font-mono text-fg-muted">{album.path}</p>
                                                <div className="text-xs text-fg-muted mt-1 flex flex-wrap gap-3">
                                                    <span>Tracks: {album.files.length}</span>
                                                    {album.disc_count && album.disc_count > 1 && (
                                                        <span>Discs: {album.disc_count}</span>
                                                    )}
                                                    {album.is_sampler && (
                                                        <span className="font-semibold text-info">Sampler</span>
                                                    )}
                                                    {album.mb_release_id && (
                                                        <span className="font-mono text-primary">
                                                            MBID: {album.mb_release_id}
                                                        </span>
                                                    )}
                                                </div>
                                            </div>

                                            <div className="flex flex-wrap items-center gap-2">
                                                {confidence > 0 && (
                                                    <span
                                                        title={album.match_breakdown?.reasons.join('\n')}
                                                        className={`px-2 py-0.5 rounded text-xs font-mono font-bold border ${
                                                            confidence >= 80
                                                                ? 'border-success/50 text-success bg-success/10'
                                                                : confidence >= 60
                                                                  ? 'border-warning/50 text-warning bg-warning/10'
                                                                  : 'border-danger/50 text-danger bg-danger/10'
                                                        }`}
                                                    >
                                                        {confidence}% Match
                                                    </span>
                                                )}
                                                <span className="px-2 py-0.5 rounded text-xs font-bold uppercase border border-border bg-surface">
                                                    {album.status || 'Pending'}
                                                </span>
                                            </div>
                                        </div>

                                        {album.warnings && album.warnings.length > 0 && (
                                            <ul className="mt-2 text-xs text-warning list-disc pl-4">
                                                {album.warnings.map((w, i) => (
                                                    <li key={i}>{w}</li>
                                                ))}
                                            </ul>
                                        )}

                                        <div className="mt-3 flex flex-wrap gap-2">
                                            <button
                                                type="button"
                                                onClick={() =>
                                                    setExpandedAlbumId(
                                                        expandedAlbumId === album.id ? null : album.id,
                                                    )
                                                }
                                                className="text-xs bg-surface hover:bg-surface-elevated border border-border px-3 py-1 rounded font-semibold"
                                            >
                                                {expandedAlbumId === album.id ? 'Hide Tracks' : 'Show Tracks'}
                                            </button>
                                            {onManualIdentify && (
                                                <button
                                                    type="button"
                                                    onClick={() => onManualIdentify(album)}
                                                    className="text-xs bg-warning text-on-accent px-3 py-1 rounded font-semibold hover:opacity-90"
                                                >
                                                    {album.status === 'Match' ? 'Change Release' : 'Deep Search'}
                                                </button>
                                            )}
                                            {onWrite && album.status === 'Match' && (
                                                <button
                                                    type="button"
                                                    onClick={() => onWrite(album)}
                                                    className="text-xs bg-primary hover:bg-primary-hover text-on-accent px-3 py-1 rounded font-semibold"
                                                >
                                                    Write This Album
                                                </button>
                                            )}
                                        </div>
                                    </div>
                                </div>

                                {expandedAlbumId === album.id && (
                                    <div className="mt-2 bg-surface rounded p-3 border border-border overflow-x-auto">
                                        <table className="w-full text-left text-xs">
                                            <thead className="text-fg-muted border-b border-border font-mono">
                                                <tr>
                                                    <th className="py-1.5 px-2">#</th>
                                                    <th className="py-1.5 px-2">Filename</th>
                                                    <th className="py-1.5 px-2">Title</th>
                                                    <th className="py-1.5 px-2">Artist</th>
                                                    <th className="py-1.5 px-2">Actions</th>
                                                </tr>
                                            </thead>
                                            <tbody className="divide-y divide-border/50">
                                                {album.files.map((f) => (
                                                    <tr key={f.path}>
                                                        <td className="py-1.5 px-2 font-mono text-fg-muted">
                                                            {f.disc_number ? `${f.disc_number}-` : ''}
                                                            {f.track_number ?? '-'}
                                                        </td>
                                                        <td className="py-1.5 px-2 font-mono">{f.filename}</td>
                                                        <td className="py-1.5 px-2">{f.title || '-'}</td>
                                                        <td className="py-1.5 px-2">{f.artist || '-'}</td>
                                                        <td className="py-1.5 px-2">
                                                            {type === 'tagged' && onDiff && (
                                                                <button
                                                                    type="button"
                                                                    onClick={() => onDiff(f)}
                                                                    className="text-primary underline font-semibold"
                                                                >
                                                                    Diff
                                                                </button>
                                                            )}
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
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
