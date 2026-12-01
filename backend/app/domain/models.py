from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class MusicFile(BaseModel):
    filename: str
    path: Path
    extension: str
    size_bytes: int
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    year: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    duration_seconds: float | None = None
    extended_tags: dict[str, str] = Field(default_factory=dict)


class MatchBreakdown(BaseModel):
    total_score: int = 0
    mb_score: int = 0
    track_count_score: int = 0
    duration_score: int = 0
    status_score: int = 0
    format_score: int = 0
    reasons: list[str] = Field(default_factory=list)


class Album(BaseModel):
    id: str  # Scan Path
    title: str
    artist: str
    year: int | None = None
    path: Path
    files: list[MusicFile] = Field(default_factory=list)

    # Extended Metadata (MusicBrainz full data)
    extended_metadata: dict[str, str] = Field(default_factory=dict)
    tracks_metadata: list[dict[str, str]] = Field(default_factory=list)

    # Identification / Match Status
    status: str = "Pending"  # Pending, Match, Unclear, NotFound
    mb_release_id: str | None = None
    cover_art_url: str | None = None
    cover_override_url: str | None = None
    local_cover_path: Path | None = None

    # Confidence & Special Cases
    confidence_score: int = 0
    match_breakdown: MatchBreakdown | None = None
    is_sampler: bool = False
    disc_count: int = 1
    warnings: list[str] = Field(default_factory=list)

    @property
    def folder_name(self) -> str:
        year_str = f" ({self.year})" if self.year else ""
        return f"{self.artist} - {self.title}{year_str}"


class OperationOptions(BaseModel):
    safe_mode: bool = True
    dry_run: bool = False
    copy_instead_of_move: bool = True
    preserve_extra_files: bool = True
    overwrite_existing: bool = False
    offline_mode: bool = False
    min_confidence: int = 75


class DryRunFileAction(BaseModel):
    filename: str
    source_path: str
    destination_path: str | None = None
    action: str  # "copy", "move", "skip_collision", "tag_only", "unsupported"
    tag_changes: dict[str, tuple[str | None, str | None]] = Field(default_factory=dict)
    collision: bool = False
    note: str | None = None


class DryRunAlbumPlan(BaseModel):
    album_id: str
    album_title: str
    artist: str
    status: str
    confidence_score: int = 0
    target_dir: str
    safe_mode: bool
    files: list[DryRunFileAction] = Field(default_factory=list)
    extra_files_preserved: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class LibraryHealthIssue(BaseModel):
    folder_path: str
    missing_cover: bool
    missing_mbid: bool
    track_count: int
    found_mbid: str | None = None
    has_cover: bool = False
    cover_endpoint: str | None = None


class UndoFileSnapshot(BaseModel):
    file_path: str
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    year: int | None = None
    track_number: int | None = None
    disc_number: int | None = None


class UndoMoveRecord(BaseModel):
    source_path: str
    destination_path: str
    copied: bool = False


class UndoSession(BaseModel):
    session_id: str
    created_at: str
    action_type: str  # "tag", "organize", "batch"
    tag_snapshots: list[UndoFileSnapshot] = Field(default_factory=list)
    move_records: list[UndoMoveRecord] = Field(default_factory=list)
    rolled_back: bool = False


class JobStatus(BaseModel):
    job_id: str
    job_type: str
    status: str  # "pending", "running", "completed", "failed"
    processed: int = 0
    total: int = 0
    progress_percent: int = 0
    current_item: str | None = None
    result: Any = None
    error: str | None = None
