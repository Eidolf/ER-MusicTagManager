import React, { useState } from 'react';
import { apiClient } from '../api/client';
import { Album, MusicBrainzRelease } from '../types/music';
import { AccessibleModal } from './AccessibleModal';

interface ManualSearchModalProps {
    album: Album;
    onClose: () => void;
    onResolve: (updatedAlbum: Album) => void;
    onError: (message: string) => void;
}

export const ManualSearchModal: React.FC<ManualSearchModalProps> = ({
    album,
    onClose,
    onResolve,
    onError,
}) => {
    const [artistQuery, setArtistQuery] = useState(album.artist === 'Unknown Artist' ? '' : album.artist);
    const [albumQuery, setAlbumQuery] = useState(album.title);
    const [results, setResults] = useState<MusicBrainzRelease[]>([]);
    const [loading, setLoading] = useState(false);
    const [analyzing, setAnalyzing] = useState(false);

    const handleSearch = async (e: React.FormEvent) => {
        e.preventDefault();
        setLoading(true);
        try {
            const data = await apiClient.searchReleases(artistQuery, albumQuery);
            setResults(data);
        } catch (err) {
            onError(err instanceof Error ? err.message : 'Search failed');
        } finally {
            setLoading(false);
        }
    };

    const handleSelect = async (releaseId: string) => {
        setAnalyzing(true);
        try {
            const updatedAlbum = await apiClient.resolveRelease(album, releaseId);
            onResolve(updatedAlbum);
            onClose();
        } catch (err) {
            onError(err instanceof Error ? err.message : 'Resolution failed');
        } finally {
            setAnalyzing(false);
        }
    };

    return (
        <AccessibleModal
            title={
                <span>
                    Manual Identification: <span className="font-mono text-sm text-fg-muted">{album.title}</span>
                </span>
            }
            onClose={onClose}
            maxWidthClass="max-w-4xl"
            zIndexClass="z-[70]"
        >
            <form onSubmit={handleSearch} className="flex flex-wrap gap-3 mb-6 items-end">
                <div className="flex-1 min-w-[180px]">
                    <label htmlFor="manual-artist" className="block text-xs font-semibold text-fg-muted mb-1">
                        Artist
                    </label>
                    <input
                        id="manual-artist"
                        className="w-full bg-surface-elevated border border-border rounded px-3 py-2 text-sm text-fg"
                        value={artistQuery}
                        onChange={(e) => setArtistQuery(e.target.value)}
                    />
                </div>
                <div className="flex-1 min-w-[180px]">
                    <label htmlFor="manual-album" className="block text-xs font-semibold text-fg-muted mb-1">
                        Album
                    </label>
                    <input
                        id="manual-album"
                        className="w-full bg-surface-elevated border border-border rounded px-3 py-2 text-sm text-fg"
                        value={albumQuery}
                        onChange={(e) => setAlbumQuery(e.target.value)}
                    />
                </div>
                <button
                    type="submit"
                    disabled={loading}
                    className="bg-primary hover:bg-primary-hover text-on-accent px-4 py-2 rounded font-bold text-sm disabled:opacity-50"
                >
                    {loading ? 'Searching...' : 'Search'}
                </button>
            </form>

            {analyzing && (
                <div className="text-center py-6 text-warning font-bold">
                    Resolving & fetching metadata...
                </div>
            )}

            <div className="space-y-2">
                {results.map((r) => {
                    const trackCount = r['track-count'] ?? '?';
                    const year = r.date || 'Unknown';
                    const label = r['label-info']?.[0]?.label?.name || '-';
                    const artistName = r['artist-credit']?.[0]?.name || 'Unknown';
                    const hasCover = Boolean(r['cover-art-archive']?.front);

                    return (
                        <div
                            key={r.id}
                            className="bg-surface-elevated/60 p-3 rounded border border-border flex justify-between items-center gap-4"
                        >
                            <div>
                                <div className="font-bold text-sm">
                                    {r.title}{' '}
                                    <span className="font-normal text-fg-muted">by {artistName}</span>
                                </div>
                                <div className="text-xs text-fg-muted flex flex-wrap items-center gap-3 mt-1">
                                    <span>Year: {year}</span>
                                    <span>Tracks: {trackCount}</span>
                                    <span>Label: {label}</span>
                                    <span>Score: {r.score ?? '-'}</span>
                                    {r.status && <span>Status: {r.status}</span>}
                                    <span className={hasCover ? 'text-success font-semibold' : 'text-fg-muted'}>
                                        {hasCover ? 'Cover: Yes' : 'Cover: No'}
                                    </span>
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => handleSelect(r.id)}
                                disabled={analyzing}
                                className="bg-success text-on-accent text-xs px-3 py-1.5 rounded font-semibold hover:opacity-90 shrink-0"
                            >
                                Select & Preview
                            </button>
                        </div>
                    );
                })}
                {results.length === 0 && !loading && (
                    <p className="text-fg-muted text-center text-sm italic py-6">
                        No results yet. Adjust search terms and click Search.
                    </p>
                )}
            </div>
        </AccessibleModal>
    );
};
