export type ThemePreference = 'light' | 'dark' | 'system';

export interface MusicFile {
    filename: string;
    path: string;
    extension: string;
    size_bytes: number;
    title?: string;
    artist?: string;
    album?: string;
    year?: number;
    track_number?: number;
    disc_number?: number;
    duration_seconds?: number;
    extended_tags?: Record<string, string>;
}

export interface MatchBreakdown {
    total_score: number;
    mb_score: number;
    track_count_score: number;
    duration_score: number;
    status_score: number;
    format_score: number;
    reasons: string[];
}

export interface Album {
    id: string;
    title: string;
    artist: string;
    year?: number;
    path: string;
    files: MusicFile[];
    status?: string;
    cover_art_url?: string;
    cover_override_url?: string;
    local_cover_path?: string;
    mb_release_id?: string;
    tracks_metadata?: Record<string, string>[];
    extended_metadata?: Record<string, string>;
    confidence_score?: number;
    match_breakdown?: MatchBreakdown;
    is_sampler?: boolean;
    disc_count?: number;
    warnings?: string[];
}

export interface OperationOptions {
    safe_mode: boolean;
    dry_run: boolean;
    copy_instead_of_move: boolean;
    preserve_extra_files: boolean;
    overwrite_existing: boolean;
    offline_mode: boolean;
    min_confidence: number;
}

export interface DryRunFileAction {
    filename: string;
    source_path: string;
    destination_path?: string;
    action: string;
    tag_changes: Record<string, [string | null, string | null]>;
    collision: boolean;
    note?: string;
}

export interface DryRunAlbumPlan {
    album_id: string;
    album_title: string;
    artist: string;
    status: string;
    confidence_score: number;
    target_dir: string;
    safe_mode: boolean;
    files: DryRunFileAction[];
    extra_files_preserved: string[];
    warnings: string[];
}

export interface MusicBrainzRelease {
    id: string;
    title: string;
    "artist-credit"?: { name: string; joinphrase?: string }[];
    "track-count"?: number;
    date?: string;
    status?: string;
    "label-info"?: { label?: { name: string } }[];
    score?: string;
    "cover-art-archive"?: { front: boolean };
}

export interface LibraryHealthIssue {
    folder_path: string;
    missing_cover: boolean;
    missing_mbid: boolean;
    track_count: number;
    found_mbid?: string;
    has_cover: boolean;
    cover_endpoint?: string;
}

export interface UndoSession {
    session_id: string;
    created_at: string;
    action_type: string;
    rolled_back: boolean;
    tag_snapshots: unknown[];
    move_records: unknown[];
}
