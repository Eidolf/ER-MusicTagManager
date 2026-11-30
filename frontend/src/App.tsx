import { useCallback, useEffect, useState } from 'react';
import { apiClient } from './api/client';
import { DetailsModal } from './components/DetailsModal';
import { DryRunModal } from './components/DryRunModal';
import { HelpModal } from './components/HelpModal';
import { LibraryHealthModal } from './components/LibraryHealthModal';
import { ManualSearchModal } from './components/ManualSearchModal';
import { MetadataDiffModal } from './components/MetadataDiffModal';
import { UndoModal } from './components/UndoModal';
import {
    Album,
    DryRunAlbumPlan,
    LibraryHealthIssue,
    MusicFile,
    OperationOptions,
    ThemePreference,
    UndoSession,
} from './types/music';

declare const __APP_VERSION__: string;

const THEME_STORAGE_KEY = 'er_mtm_theme_mode';

function resolveThemeClass(pref: ThemePreference): 'light' | 'dark' {
    if (pref === 'light' || pref === 'dark') return pref;
    if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
        return 'dark';
    }
    return 'dark';
}

function App() {
    // Theme Engine (ER-DesignSystem: light | dark | system)
    const [themePref, setThemePref] = useState<ThemePreference>(() => {
        try {
            const saved = localStorage.getItem(THEME_STORAGE_KEY);
            if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
        } catch {
            // Storage blocked: continue with in-memory default
        }
        return 'dark';
    });
    const [storageWarning, setStorageWarning] = useState<string | null>(null);

    useEffect(() => {
        const apply = () => {
            const resolved = resolveThemeClass(themePref);
            document.documentElement.classList.toggle('dark', resolved === 'dark');
        };
        apply();

        const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
        const onChange = () => {
            if (themePref === 'system') apply();
        };
        mq?.addEventListener('change', onChange);
        return () => mq?.removeEventListener('change', onChange);
    }, [themePref]);

    const handleThemeChange = (next: ThemePreference) => {
        setThemePref(next);
        try {
            localStorage.setItem(THEME_STORAGE_KEY, next);
            setStorageWarning(null);
        } catch {
            setStorageWarning('Theme preference could not be persisted (storage unavailable).');
        }
    };

    // System & Connectivity State
    const [status, setStatus] = useState('Connecting...');
    const [mbStatus, setMbStatus] = useState<{ status: string; message: string }>({
        status: 'checking',
        message: 'Checking...',
    });
    const [notice, setNotice] = useState<{ kind: 'info' | 'error' | 'success'; text: string } | null>(null);

    // Inputs & Options (Safe Mode ON by default)
    const [inputPath, setInputPath] = useState('');
    const [outputPath, setOutputPath] = useState('');
    const [options, setOptions] = useState<OperationOptions>({
        safe_mode: true,
        dry_run: false,
        copy_instead_of_move: true,
        preserve_extra_files: true,
        overwrite_existing: false,
        offline_mode: false,
        min_confidence: 75,
    });
    const [isProcessing, setIsProcessing] = useState(false);

    // Data & Progress
    const [stats, setStats] = useState({ scanned: 0, identified: 0, tagged: 0 });
    const [scannedAlbums, setScannedAlbums] = useState<Album[]>([]);
    const [identifiedAlbums, setIdentifiedAlbums] = useState<Album[]>([]);
    const [taggedAlbums, setTaggedAlbums] = useState<Album[]>([]);
    const [organizeProgress, setOrganizeProgress] = useState(0);

    // Modals
    const [viewDetails, setViewDetails] = useState<string | null>(null);
    const [diffFile, setDiffFile] = useState<{ file: MusicFile; original?: MusicFile } | null>(null);
    const [manualFixAlbum, setManualFixAlbum] = useState<Album | null>(null);
    const [libraryHealthResults, setLibraryHealthResults] = useState<LibraryHealthIssue[] | null>(null);
    const [isHealthScanning, setIsHealthScanning] = useState(false);
    const [dryRunPlans, setDryRunPlans] = useState<DryRunAlbumPlan[] | null>(null);
    const [undoSessions, setUndoSessions] = useState<UndoSession[] | null>(null);
    const [undoBusyId, setUndoBusyId] = useState<string | null>(null);
    const [showHelp, setShowHelp] = useState(false);
    const [confirmShutdown, setConfirmShutdown] = useState(false);

    useEffect(() => {
        apiClient
            .checkHealth()
            .then(() => setStatus('Online'))
            .catch(() => setStatus('Offline'));
        apiClient
            .checkMusicBrainz()
            .then(setMbStatus)
            .catch(() => setMbStatus({ status: 'offline', message: 'Connection Failed' }));
    }, []);

    const runScanAndIdentify = useCallback(
        async (targetInput: string) => {
            if (!targetInput.trim() || !outputPath.trim()) {
                setNotice({ kind: 'error', text: 'Please enter both Input and Output directories.' });
                return;
            }
            setNotice(null);
            setIsProcessing(true);
            setOrganizeProgress(0);
            setScannedAlbums([]);
            setIdentifiedAlbums([]);
            setTaggedAlbums([]);

            try {
                setStatus('Scanning...');
                const albums = await apiClient.scanDirectory(targetInput, outputPath);
                if (albums.length === 0) {
                    setStatus('No files found');
                    setNotice({ kind: 'info', text: `No audio files found in: ${targetInput}` });
                    return;
                }
                setScannedAlbums(albums);
                const totalFiles = albums.reduce((acc, a) => acc + a.files.length, 0);
                setStats({ scanned: totalFiles, identified: 0, tagged: 0 });

                setStatus(options.offline_mode ? 'Preparing Offline...' : 'Identifying...');
                const identified = await apiClient.identifyAlbums(albums, options);
                setIdentifiedAlbums(identified);

                const matchedCount = identified.filter((a) => a.status === 'Match').length;
                setStats((prev) => ({ ...prev, identified: matchedCount }));
                setStatus('Ready for Review');
                setNotice({
                    kind: 'info',
                    text: `Identified ${matchedCount} of ${identified.length} album(s). Review matches or preview before writing.`,
                });
            } catch (err) {
                setStatus('Error');
                setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
            } finally {
                setIsProcessing(false);
            }
        },
        [options, outputPath],
    );

    const handleHealthScan = async () => {
        if (!inputPath.trim()) {
            setNotice({ kind: 'error', text: 'Please enter an Input Directory to run the Health Check.' });
            return;
        }
        setNotice(null);
        setIsHealthScanning(true);
        setStatus('Health Checking...');
        try {
            const data = await apiClient.scanLibraryHealth(inputPath);
            setLibraryHealthResults(data);
            setStatus('Online');
        } catch (err) {
            setStatus('Error');
            setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
        } finally {
            setIsHealthScanning(false);
        }
    };

    const handlePreviewDryRun = async (subset?: Album[]) => {
        const targets = (subset || identifiedAlbums).filter((a) => a.status === 'Match');
        if (targets.length === 0) {
            setNotice({ kind: 'info', text: 'No matched albums available to preview.' });
            return;
        }
        try {
            const res = await apiClient.previewOrganize(targets, outputPath, options);
            setDryRunPlans(res.plans);
        } catch (err) {
            setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
        }
    };

    const executeWriteAndOrganize = async (subset?: Album[]) => {
        const targets = (subset || identifiedAlbums).filter((a) => a.status === 'Match');
        if (targets.length === 0) return;

        setIsProcessing(true);
        setDryRunPlans(null);
        setNotice(null);

        try {
            setStatus('Tagging...');
            const tagged = await apiClient.tagAlbums(targets, options);
            setTaggedAlbums((prev) => {
                const byId = new Map(prev.map((a) => [a.id, a]));
                tagged.forEach((a) => byId.set(a.id, a));
                return Array.from(byId.values());
            });
            const taggedFiles = tagged.reduce((acc, a) => acc + a.files.length, 0);
            setStats((prev) => ({ ...prev, tagged: taggedFiles }));

            setStatus('Organizing...');
            setOrganizeProgress(50);
            const orgResult = await apiClient.organizeAlbums(tagged, outputPath, options);
            setOrganizeProgress(100);
            setStatus('Finished');
            setNotice({
                kind: 'success',
                text: `Processed ${orgResult.moved} album(s) (${
                    options.safe_mode ? 'Safe Mode: copied' : 'moved'
                }).${orgResult.undo_session_id ? ` Undo ID: #${orgResult.undo_session_id}` : ''}`,
            });
        } catch (err) {
            setStatus('Error');
            setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
        } finally {
            setIsProcessing(false);
        }
    };

    const handleManualResolve = (updatedAlbum: Album) => {
        setIdentifiedAlbums((prev) => prev.map((a) => (a.id === updatedAlbum.id ? updatedAlbum : a)));
        setScannedAlbums((prev) => prev.map((a) => (a.id === updatedAlbum.id ? updatedAlbum : a)));
        const matched = identifiedAlbums.filter((a) =>
            a.id === updatedAlbum.id ? updatedAlbum.status === 'Match' : a.status === 'Match',
        ).length;
        setStats((prev) => ({ ...prev, identified: matched }));
    };

    const handleUpdateCover = (albumId: string, url: string) => {
        const update = (a: Album) => (a.id === albumId ? { ...a, cover_override_url: url } : a);
        setScannedAlbums((prev) => prev.map(update));
        setIdentifiedAlbums((prev) => prev.map(update));
        setTaggedAlbums((prev) => prev.map(update));
    };

    const handleDiff = (file: MusicFile) => {
        let original: MusicFile | undefined;
        for (const alb of scannedAlbums) {
            const found = alb.files.find((f) => f.filename === file.filename && f.size_bytes === file.size_bytes);
            if (found) {
                original = found;
                break;
            }
        }
        setDiffFile({ file, original });
    };

    const openUndoJournal = async () => {
        try {
            const sessions = await apiClient.listUndoSessions();
            setUndoSessions(sessions);
        } catch (err) {
            setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
        }
    };

    const handleRollback = async (sessionId: string) => {
        setUndoBusyId(sessionId);
        try {
            const res = await apiClient.rollbackUndoSession(sessionId);
            setNotice({
                kind: 'success',
                text: `Rolled back #${res.session_id}: ${res.restored_moves} file(s), ${res.restored_tags} tag snapshot(s).`,
            });
            const updated = await apiClient.listUndoSessions();
            setUndoSessions(updated);
        } catch (err) {
            setNotice({ kind: 'error', text: err instanceof Error ? err.message : String(err) });
        } finally {
            setUndoBusyId(null);
        }
    };

    const unidentifiedCount = identifiedAlbums.filter((a) => a.status !== 'Match').length;
    const matchedCount = identifiedAlbums.filter((a) => a.status === 'Match').length;

    const modalInfo = (() => {
        if (viewDetails === 'scanned') return { title: 'Scanned Albums', data: scannedAlbums };
        if (viewDetails === 'identified') return { title: 'Identified Albums (MusicBrainz)', data: identifiedAlbums };
        if (viewDetails === 'tagged') return { title: 'Tagged Albums', data: taggedAlbums };
        if (viewDetails === 'unidentified') {
            return {
                title: 'Albums Needing Review',
                data: identifiedAlbums.filter((a) => a.status !== 'Match'),
            };
        }
        return null;
    })();

    return (
        <div className="min-h-screen bg-bg text-fg font-sans p-6 md:p-8">
            <header className="mb-8 flex flex-col gap-5 max-w-7xl mx-auto">
                <div className="flex flex-wrap items-center justify-between gap-4">
                    <div className="flex items-center gap-3">
                        <img
                            src="/logo.png"
                            alt="ER-MusicTagManager Logo"
                            className="w-11 h-11 rounded-lg object-contain bg-surface border border-border"
                        />
                        <h1 className="text-2xl md:text-3xl font-bold tracking-tight text-primary">
                            ER-MusicTagManager
                        </h1>
                    </div>

                    <div className="flex flex-wrap items-center gap-3 text-xs md:text-sm">
                        <span className="text-fg-muted">
                            System:{' '}
                            <strong className={status === 'Error' ? 'text-danger' : 'text-success'}>{status}</strong>
                        </span>
                        <span className="text-fg-muted">
                            MB API:{' '}
                            <strong className={mbStatus.status === 'online' ? 'text-success' : 'text-danger'}>
                                {mbStatus.status === 'online' ? 'Online' : 'Offline'}
                            </strong>
                        </span>

                        <div className="flex items-center gap-1 border border-border rounded-lg p-0.5 bg-surface">
                            <label htmlFor="theme-select" className="sr-only">
                                Theme Mode
                            </label>
                            <select
                                id="theme-select"
                                value={themePref}
                                onChange={(e) => handleThemeChange(e.target.value as ThemePreference)}
                                className="bg-transparent text-fg text-xs px-2 py-1 rounded focus:outline-none"
                            >
                                <option value="dark">Dark</option>
                                <option value="light">Light</option>
                                <option value="system">System</option>
                            </select>
                        </div>

                        <button
                            type="button"
                            onClick={openUndoJournal}
                            className="bg-surface hover:bg-surface-elevated border border-border px-3 py-1.5 rounded font-semibold text-xs"
                        >
                            Undo Journal
                        </button>
                        <button
                            type="button"
                            onClick={() => setShowHelp(true)}
                            aria-label="Open Guide"
                            className="bg-surface hover:bg-surface-elevated border border-border w-8 h-8 rounded-full font-bold"
                        >
                            ?
                        </button>
                        <button
                            type="button"
                            onClick={() => setConfirmShutdown(true)}
                            aria-label="Shutdown Application"
                            className="bg-danger/15 hover:bg-danger/25 text-danger border border-danger/40 px-2.5 py-1.5 rounded font-semibold text-xs"
                        >
                            Quit
                        </button>
                    </div>
                </div>

                {(notice || storageWarning) && (
                    <div
                        role="status"
                        className={`p-3 rounded-lg border text-sm flex justify-between items-center ${
                            notice?.kind === 'error'
                                ? 'bg-danger/10 border-danger/40 text-danger'
                                : notice?.kind === 'success'
                                  ? 'bg-success/10 border-success/40 text-success'
                                  : 'bg-info/10 border-info/40 text-info'
                        }`}
                    >
                        <span>{notice?.text || storageWarning}</span>
                        <button
                            type="button"
                            onClick={() => {
                                setNotice(null);
                                setStorageWarning(null);
                            }}
                            className="ml-4 font-bold px-2"
                            aria-label="Dismiss notification"
                        >
                            &times;
                        </button>
                    </div>
                )}

                <div className="bg-surface p-4 rounded-xl border border-border space-y-4">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label htmlFor="input-dir" className="block text-xs text-fg-muted uppercase font-semibold mb-1">
                                Input Directory (Scan)
                            </label>
                            <input
                                id="input-dir"
                                type="text"
                                value={inputPath}
                                onChange={(e) => setInputPath(e.target.value)}
                                placeholder="e.g. /data/input or C:\Users\Music"
                                className="w-full bg-surface-elevated border border-border rounded px-3 py-2 text-sm text-fg"
                            />
                        </div>
                        <div>
                            <label htmlFor="output-dir" className="block text-xs text-fg-muted uppercase font-semibold mb-1">
                                Output Directory (Organize)
                            </label>
                            <input
                                id="output-dir"
                                type="text"
                                value={outputPath}
                                onChange={(e) => setOutputPath(e.target.value)}
                                placeholder="e.g. /data/output or C:\Users\Sorted"
                                className="w-full bg-surface-elevated border border-border rounded px-3 py-2 text-sm text-fg"
                            />
                        </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t border-border">
                        <div className="flex flex-wrap items-center gap-5 text-xs">
                            <label className="flex items-center gap-2 cursor-pointer font-semibold">
                                <input
                                    type="checkbox"
                                    checked={options.safe_mode}
                                    onChange={(e) =>
                                        setOptions((prev) => ({
                                            ...prev,
                                            safe_mode: e.target.checked,
                                            copy_instead_of_move: e.target.checked,
                                        }))
                                    }
                                />
                                <span>Safe Mode (Copy only, never delete source)</span>
                            </label>

                            <label className="flex items-center gap-2 cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={options.offline_mode}
                                    onChange={(e) =>
                                        setOptions((prev) => ({ ...prev, offline_mode: e.target.checked }))
                                    }
                                />
                                <span>Offline Mode</span>
                            </label>

                            <label className="flex items-center gap-2">
                                <span>Min Confidence: {options.min_confidence}%</span>
                                <input
                                    type="range"
                                    min={50}
                                    max={95}
                                    step={5}
                                    value={options.min_confidence}
                                    onChange={(e) =>
                                        setOptions((prev) => ({ ...prev, min_confidence: Number(e.target.value) }))
                                    }
                                />
                            </label>
                        </div>

                        <div className="flex flex-wrap gap-3">
                            <button
                                type="button"
                                onClick={handleHealthScan}
                                disabled={isProcessing || isHealthScanning}
                                className="bg-surface-elevated hover:bg-border/50 border border-border text-fg font-semibold py-2 px-4 rounded text-sm disabled:opacity-50"
                            >
                                {isHealthScanning ? 'Checking...' : 'Library Health Check'}
                            </button>
                            <button
                                type="button"
                                onClick={() => runScanAndIdentify(inputPath)}
                                disabled={isProcessing || isHealthScanning}
                                className="bg-primary hover:bg-primary-hover text-on-accent font-bold py-2 px-5 rounded text-sm disabled:opacity-50"
                            >
                                {isProcessing ? 'Processing...' : 'Scan & Identify'}
                            </button>
                        </div>
                    </div>
                </div>
            </header>

            <div className="max-w-7xl mx-auto space-y-6">
                {identifiedAlbums.length > 0 && unidentifiedCount > 0 && (
                    <div className="bg-danger/10 border border-danger/40 p-4 rounded-xl flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <h2 className="font-bold text-base text-danger">
                                {unidentifiedCount} Album(s) Need Review
                            </h2>
                            <p className="text-sm text-fg-muted">
                                {matchedCount} album(s) matched. Resolve unclear albums or preview matched ones.
                            </p>
                        </div>
                        <button
                            type="button"
                            onClick={() => setViewDetails('unidentified')}
                            className="bg-danger text-on-accent px-4 py-2 rounded font-bold text-sm hover:opacity-90"
                        >
                            Review &amp; Fix
                        </button>
                    </div>
                )}

                {identifiedAlbums.length > 0 && matchedCount > 0 && (
                    <div className="bg-success/10 border border-success/40 p-4 rounded-xl flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <h2 className="font-bold text-base text-success">
                                {matchedCount} Album(s) Ready to Write &amp; Organize
                            </h2>
                            <p className="text-sm text-fg-muted">
                                {options.safe_mode
                                    ? 'Safe Mode active: files will be copied and source folders preserved.'
                                    : 'Move Mode active: files will be moved and empty source folders removed.'}
                            </p>
                        </div>
                        <div className="flex flex-wrap gap-3">
                            <button
                                type="button"
                                onClick={() => handlePreviewDryRun()}
                                disabled={isProcessing}
                                className="bg-surface hover:bg-surface-elevated border border-border px-4 py-2 rounded font-bold text-sm disabled:opacity-50"
                            >
                                Preview (Dry-Run)
                            </button>
                            <button
                                type="button"
                                onClick={() => executeWriteAndOrganize()}
                                disabled={isProcessing}
                                className="bg-success text-on-accent px-5 py-2 rounded font-bold text-sm hover:opacity-90 disabled:opacity-50"
                            >
                                Write &amp; Organize ({matchedCount})
                            </button>
                        </div>
                    </div>
                )}

                <main className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
                    <button
                        type="button"
                        onClick={() => setViewDetails('scanned')}
                        className="text-left bg-surface p-5 rounded-xl border border-border hover:border-primary transition-colors"
                    >
                        <h2 className="text-lg font-semibold mb-1">1. Scan Library</h2>
                        <p className="text-fg-muted text-xs mb-4">Analyze input directory.</p>
                        <div className="flex justify-between items-end">
                            <span className="text-3xl font-mono">{stats.scanned}</span>
                            <span className="text-xs text-fg-muted uppercase">Files</span>
                        </div>
                    </button>

                    <button
                        type="button"
                        onClick={() => setViewDetails('identified')}
                        className="text-left bg-surface p-5 rounded-xl border border-border hover:border-primary transition-colors"
                    >
                        <h2 className="text-lg font-semibold mb-1">2. Identify</h2>
                        <p className="text-fg-muted text-xs mb-4">Match with MusicBrainz.</p>
                        <div className="flex justify-between items-end">
                            <span className="text-3xl font-mono">{stats.identified}</span>
                            <span className="text-xs text-fg-muted uppercase">Matched</span>
                        </div>
                    </button>

                    <button
                        type="button"
                        onClick={() => setViewDetails('tagged')}
                        className="text-left bg-surface p-5 rounded-xl border border-border hover:border-primary transition-colors"
                    >
                        <h2 className="text-lg font-semibold mb-1">3. Write Tags</h2>
                        <p className="text-fg-muted text-xs mb-4">Embed verified metadata.</p>
                        <div className="flex justify-between items-end">
                            <span className="text-3xl font-mono">{stats.tagged}</span>
                            <span className="text-xs text-fg-muted uppercase">Files</span>
                        </div>
                    </button>

                    <button
                        type="button"
                        onClick={() => setViewDetails('tagged')}
                        className="text-left bg-surface p-5 rounded-xl border border-border hover:border-primary transition-colors"
                    >
                        <h2 className="text-lg font-semibold mb-1">4. Organize</h2>
                        <p className="text-fg-muted text-xs mb-4">
                            {options.safe_mode ? 'Copy to clean folders.' : 'Move to clean folders.'}
                        </p>
                        <div className="w-full bg-surface-elevated h-2 rounded-full overflow-hidden mt-4">
                            <div
                                className="bg-success h-full transition-all"
                                style={{ width: `${organizeProgress}%` }}
                            />
                        </div>
                    </button>
                </main>
            </div>

            {viewDetails && modalInfo && (
                <DetailsModal
                    title={modalInfo.title}
                    data={modalInfo.data}
                    onClose={() => setViewDetails(null)}
                    type={viewDetails}
                    onDiff={handleDiff}
                    onManualIdentify={setManualFixAlbum}
                    onWrite={(album) => executeWriteAndOrganize([album])}
                    onUpdateCover={handleUpdateCover}
                />
            )}

            {diffFile && <MetadataDiffModal file={diffFile.file} original={diffFile.original} onClose={() => setDiffFile(null)} />}

            {libraryHealthResults && (
                <LibraryHealthModal
                    results={libraryHealthResults}
                    onClose={() => setLibraryHealthResults(null)}
                    onFixFolder={(folderPath) => {
                        setInputPath(folderPath);
                        runScanAndIdentify(folderPath);
                    }}
                />
            )}

            {manualFixAlbum && (
                <ManualSearchModal
                    album={manualFixAlbum}
                    onClose={() => setManualFixAlbum(null)}
                    onResolve={handleManualResolve}
                    onError={(text) => setNotice({ kind: 'error', text })}
                />
            )}

            {dryRunPlans && (
                <DryRunModal
                    plans={dryRunPlans}
                    onClose={() => setDryRunPlans(null)}
                    onConfirmExecute={() => executeWriteAndOrganize()}
                    isProcessing={isProcessing}
                />
            )}

            {undoSessions && (
                <UndoModal
                    sessions={undoSessions}
                    onRollback={handleRollback}
                    onClose={() => setUndoSessions(null)}
                    busyId={undoBusyId}
                />
            )}

            {showHelp && <HelpModal onClose={() => setShowHelp(false)} />}

            {confirmShutdown && (
                <div
                    role="dialog"
                    aria-modal="true"
                    className="fixed inset-0 bg-black/75 flex items-center justify-center z-[90] p-4"
                >
                    <div className="bg-surface text-fg border border-border rounded-xl p-6 max-w-sm w-full space-y-4">
                        <h2 className="font-bold text-lg">Shut down application?</h2>
                        <p className="text-sm text-fg-muted">This will stop the local backend server.</p>
                        <div className="flex justify-end gap-2">
                            <button
                                type="button"
                                onClick={() => setConfirmShutdown(false)}
                                className="px-4 py-1.5 rounded border border-border text-sm"
                            >
                                Cancel
                            </button>
                            <button
                                type="button"
                                onClick={async () => {
                                    setConfirmShutdown(false);
                                    try {
                                        await apiClient.shutdownApp();
                                        setStatus('Offline');
                                        setNotice({ kind: 'info', text: 'Server shutting down.' });
                                    } catch (err) {
                                        setNotice({
                                            kind: 'error',
                                            text: err instanceof Error ? err.message : 'Shutdown failed',
                                        });
                                    }
                                }}
                                className="px-4 py-1.5 rounded bg-danger text-on-accent text-sm font-semibold"
                            >
                                Shut Down
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <footer className="mt-16 text-center text-fg-muted text-xs">
                <p>
                    &copy; 2026 ER-MusicTagManager.{' '}
                    <span>v{typeof __APP_VERSION__ !== 'undefined' ? __APP_VERSION__ : 'dev'}</span>
                </p>
            </footer>
        </div>
    );
}

export default App;
