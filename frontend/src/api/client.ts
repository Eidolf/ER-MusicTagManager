import {
    Album,
    DryRunAlbumPlan,
    LibraryHealthIssue,
    MusicBrainzRelease,
    OperationOptions,
    UndoSession,
} from '../types/music';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
    const res = await fetch(url, init);
    if (!res.ok) {
        let detail = res.statusText;
        try {
            const body = await res.json();
            detail = body.detail || JSON.stringify(body);
        } catch {
            detail = await res.text().catch(() => res.statusText);
        }
        throw new Error(detail || `HTTP ${res.status}`);
    }
    return res.json() as Promise<T>;
}

export const apiClient = {
    checkHealth: () => requestJson<{ status: string }>('/api/v1/health'),
    checkMusicBrainz: () => requestJson<{ status: string; message: string }>('/api/v1/connectivity/musicbrainz'),
    scanDirectory: (input_path: string, output_path: string) =>
        requestJson<Album[]>('/api/v1/scan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ input_path, output_path }),
        }),
    identifyAlbums: (albums: Album[], options: OperationOptions) =>
        requestJson<Album[]>('/api/v1/identify/with-options', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ albums, options }),
        }),
    searchReleases: (artist: string, album: string) =>
        requestJson<MusicBrainzRelease[]>('/api/v1/identify/search', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ artist, album }),
        }),
    resolveRelease: (album: Album, mb_release_id: string) =>
        requestJson<Album>('/api/v1/identify/resolve', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ album, mb_release_id }),
        }),
    tagAlbums: (albums: Album[], options: OperationOptions) =>
        requestJson<Album[]>('/api/v1/tag/with-options', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ albums, options }),
        }),
    previewOrganize: (albums: Album[], output_path: string, options: OperationOptions) =>
        requestJson<{ plans: DryRunAlbumPlan[] }>('/api/v1/organize/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ albums, output_path, options }),
        }),
    organizeAlbums: (albums: Album[], output_path: string, options: OperationOptions) =>
        requestJson<{ attempted: number; moved: number; safe_mode: boolean; undo_session_id?: string }>(
            '/api/v1/organize',
            {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ albums, output_path, options }),
            },
        ),
    scanLibraryHealth: (input_path: string) =>
        requestJson<LibraryHealthIssue[]>('/api/v1/library-scan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ input_path }),
        }),
    listUndoSessions: () => requestJson<UndoSession[]>('/api/v1/undo/sessions'),
    rollbackUndoSession: (session_id: string) =>
        requestJson<{ session_id: string; restored_moves: number; restored_tags: number }>(
            `/api/v1/undo/rollback/${encodeURIComponent(session_id)}`,
            { method: 'POST' },
        ),
    shutdownApp: () => requestJson<{ status: string; message: string }>('/api/v1/system/shutdown', { method: 'POST' }),
};
