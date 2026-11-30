import asyncio
import shutil
from pathlib import Path
from typing import Any

from app.core.logging import get_logger
from app.core.security import validate_directory_path, validate_file_path
from app.domain.models import (
    Album,
    DryRunAlbumPlan,
    DryRunFileAction,
    OperationOptions,
    UndoMoveRecord,
)
from app.services.tagging import match_files_to_tracks
from app.services.undo import UndoService

logger = get_logger(__name__)

EXTRA_PRESERVE_EXTENSIONS = {".cue", ".log", ".m3u", ".m3u8", ".nfo", ".txt", ".pdf", ".jpg", ".jpeg", ".png"}


def _sanitize_name(value: str) -> str:
    cleaned = "".join(x for x in value if x.isalnum() or x in "._- ").strip()
    return cleaned or "Unknown"


class OrganizationService:
    def __init__(self, output_base_path: str, undo_service: UndoService | None = None) -> None:
        self.output_base = validate_directory_path(output_base_path, must_exist=False)
        self.undo_service = undo_service or UndoService()

    def _compute_target_dir(self, album: Album) -> Path:
        safe_artist = _sanitize_name(album.artist)
        safe_album = _sanitize_name(album.title)
        folder_name = f"{safe_artist} - {safe_album}"
        if album.year:
            folder_name += f" ({album.year})"
        return self.output_base / safe_artist / folder_name

    def plan_album(self, album: Album, options: OperationOptions | None = None) -> DryRunAlbumPlan:
        """Build a non-destructive preview plan of all file and tag operations."""
        opts = options or OperationOptions()
        target_dir = self._compute_target_dir(album)
        use_copy = opts.safe_mode or opts.copy_instead_of_move
        track_map = match_files_to_tracks(album.files, album.tracks_metadata)

        file_actions: list[DryRunFileAction] = []
        warnings = list(album.warnings)

        for idx, file in enumerate(album.files):
            dest = target_dir / file.filename
            collision = dest.exists()
            action = "copy" if use_copy else "move"
            note: str | None = None

            if collision and not opts.overwrite_existing:
                action = "skip_collision"
                note = f"Destination already exists: {dest.name}"

            tm = track_map.get(idx, {})
            tag_changes: dict[str, tuple[str | None, str | None]] = {}
            new_title = tm.get("title")
            if new_title and new_title != file.title:
                tag_changes["title"] = (file.title, new_title)
            new_artist = tm.get("artist") or album.artist
            if new_artist != file.artist:
                tag_changes["artist"] = (file.artist, new_artist)
            if album.title != file.album:
                tag_changes["album"] = (file.album, album.title)
            if album.year != file.year:
                tag_changes["year"] = (str(file.year) if file.year else None, str(album.year) if album.year else None)

            file_actions.append(
                DryRunFileAction(
                    filename=file.filename,
                    source_path=str(file.path),
                    destination_path=str(dest),
                    action=action,
                    tag_changes=tag_changes,
                    collision=collision,
                    note=note,
                )
            )

        extra_files: list[str] = []
        if opts.preserve_extra_files and album.path.exists():
            for item in album.path.rglob("*"):
                if item.is_file() and item.suffix.lower() in EXTRA_PRESERVE_EXTENSIONS:
                    extra_files.append(item.name)

        return DryRunAlbumPlan(
            album_id=album.id,
            album_title=album.title,
            artist=album.artist,
            status=album.status,
            confidence_score=album.confidence_score,
            target_dir=str(target_dir),
            safe_mode=opts.safe_mode,
            files=file_actions,
            extra_files_preserved=extra_files,
            warnings=warnings,
        )

    def _organize_album_sync(
        self, album: Album, options: OperationOptions
    ) -> tuple[bool, list[UndoMoveRecord]]:
        target_dir = self._compute_target_dir(album)
        target_dir.mkdir(parents=True, exist_ok=True)
        use_copy = options.safe_mode or options.copy_instead_of_move
        move_records: list[UndoMoveRecord] = []

        for file in album.files:
            source = validate_file_path(file.path, must_exist=False)
            destination = target_dir / file.filename
            if not source.exists():
                continue

            if destination.exists() and not options.overwrite_existing:
                msg = f"Skipped collision: {destination}"
                logger.warning(msg)
                album.warnings.append(msg)
                continue

            if use_copy:
                shutil.copy2(str(source), str(destination))
            else:
                shutil.move(str(source), str(destination))
                file.path = destination

            move_records.append(
                UndoMoveRecord(
                    source_path=str(source),
                    destination_path=str(destination),
                    copied=use_copy,
                )
            )

        if options.preserve_extra_files and album.path.exists():
            for item in album.path.iterdir():
                if item.is_file() and item.suffix.lower() in EXTRA_PRESERVE_EXTENSIONS:
                    dest_extra = target_dir / item.name
                    if dest_extra.exists() and not options.overwrite_existing:
                        continue
                    if use_copy:
                        shutil.copy2(str(item), str(dest_extra))
                    else:
                        shutil.move(str(item), str(dest_extra))
                    move_records.append(
                        UndoMoveRecord(
                            source_path=str(item),
                            destination_path=str(dest_extra),
                            copied=use_copy,
                        )
                    )

        # Safe Mode NEVER deletes source folders; non-safe mode ONLY removes empty directories
        if not options.safe_mode and not use_copy and album.path.exists() and album.path.is_dir():
            try:
                if not any(album.path.iterdir()):
                    album.path.rmdir()
                    logger.info("Removed empty source directory", path=str(album.path))
            except OSError as exc:
                logger.warning("Cleanup skipped for non-empty directory", path=str(album.path), error=str(exc))

        return True, move_records

    async def organize_album(
        self, album: Album, options: OperationOptions | None = None
    ) -> tuple[bool, list[UndoMoveRecord]]:
        opts = options or OperationOptions()
        if opts.dry_run:
            return True, []
        return await asyncio.to_thread(self._organize_album_sync, album, opts)

    async def organize_all(
        self,
        albums: list[Album],
        options: OperationOptions | None = None,
        progress_cb: Any = None,
    ) -> dict[str, Any]:
        opts = options or OperationOptions()
        if opts.dry_run:
            plans = [self.plan_album(a, opts) for a in albums if a.status == "Match"]
            return {
                "attempted": len(albums),
                "moved": 0,
                "dry_run": True,
                "plans": [p.model_dump() for p in plans],
            }

        matched = [a for a in albums if a.status == "Match"]
        all_moves: list[UndoMoveRecord] = []
        moved_count = 0
        total = len(matched)

        for idx, album in enumerate(matched, start=1):
            ok, records = await self.organize_album(album, opts)
            if ok:
                moved_count += 1
                all_moves.extend(records)
            if progress_cb:
                progress_cb(idx, total, album.title)

        session_id: str | None = None
        if all_moves:
            session = self.undo_service.create_session("organize", move_records=all_moves)
            session_id = session.session_id

        return {
            "attempted": len(albums),
            "moved": moved_count,
            "safe_mode": opts.safe_mode,
            "undo_session_id": session_id,
        }
