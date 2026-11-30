import asyncio
import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

import mutagen
from mutagen.easyid3 import EasyID3

from app.core.logging import get_logger
from app.core.settings import settings
from app.domain.models import MusicFile, UndoFileSnapshot, UndoMoveRecord, UndoSession

logger = get_logger(__name__)


class UndoService:
    """Records tag snapshots and file moves into local JSON journals for 1-click rollback."""

    def __init__(self, journal_dir: Path | None = None) -> None:
        self.journal_dir = journal_dir or settings.UNDO_JOURNAL_DIR

    def snapshot_files(self, files: list[MusicFile]) -> list[UndoFileSnapshot]:
        return [
            UndoFileSnapshot(
                file_path=str(f.path),
                title=f.title,
                artist=f.artist,
                album=f.album,
                year=f.year,
                track_number=f.track_number,
                disc_number=f.disc_number,
            )
            for f in files
        ]

    def create_session(
        self,
        action_type: str,
        tag_snapshots: list[UndoFileSnapshot] | None = None,
        move_records: list[UndoMoveRecord] | None = None,
    ) -> UndoSession:
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        session = UndoSession(
            session_id=uuid.uuid4().hex[:12],
            created_at=datetime.now(UTC).isoformat(),
            action_type=action_type,
            tag_snapshots=tag_snapshots or [],
            move_records=move_records or [],
        )
        session_path = self.journal_dir / f"{session.session_id}.json"
        session_path.write_text(session.model_dump_json(indent=2), encoding="utf-8")
        return session

    def list_sessions(self) -> list[UndoSession]:
        if not self.journal_dir.exists():
            return []
        sessions: list[UndoSession] = []
        for path in sorted(self.journal_dir.glob("*.json"), reverse=True):
            try:
                sessions.append(UndoSession.model_validate_json(path.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("Failed to parse undo journal", path=str(path), error=str(exc))
        return sessions

    def _restore_file_tags(self, snap: UndoFileSnapshot) -> None:
        path = Path(snap.file_path)
        if not path.exists():
            return
        ext = path.suffix.lower()
        try:
            if ext == ".mp3":
                audio = EasyID3(path)
                if snap.title is not None:
                    audio["title"] = snap.title
                if snap.artist is not None:
                    audio["artist"] = snap.artist
                if snap.album is not None:
                    audio["album"] = snap.album
                if snap.year is not None:
                    audio["date"] = str(snap.year)
                if snap.track_number is not None:
                    audio["tracknumber"] = str(snap.track_number)
                if snap.disc_number is not None:
                    audio["discnumber"] = str(snap.disc_number)
                audio.save(v2_version=3)
            elif ext in {".flac", ".ogg"}:
                audio = mutagen.File(path)
                if audio is not None:
                    if snap.title is not None:
                        audio["title"] = snap.title
                    if snap.artist is not None:
                        audio["artist"] = snap.artist
                    if snap.album is not None:
                        audio["album"] = snap.album
                    if snap.year is not None:
                        audio["date"] = str(snap.year)
                    if snap.track_number is not None:
                        audio["tracknumber"] = str(snap.track_number)
                    if snap.disc_number is not None:
                        audio["discnumber"] = str(snap.disc_number)
                    audio.save()
        except Exception as exc:
            logger.error("Failed to restore tags during undo", file=str(path), error=str(exc))

    def _rollback_sync(self, session_id: str) -> dict[str, int | str | bool]:
        session_path = self.journal_dir / f"{session_id}.json"
        if not session_path.exists():
            raise FileNotFoundError(f"Undo session not found: {session_id}")

        session = UndoSession.model_validate_json(session_path.read_text(encoding="utf-8"))
        if session.rolled_back:
            return {"session_id": session_id, "restored_moves": 0, "restored_tags": 0, "already_rolled_back": True}

        restored_moves = 0
        for rec in reversed(session.move_records):
            dest = Path(rec.destination_path)
            src = Path(rec.source_path)
            if not dest.exists():
                continue
            if rec.copied:
                dest.unlink()
                restored_moves += 1
            else:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dest), str(src))
                restored_moves += 1
            # Clean empty destination directories safely
            try:
                if dest.parent.exists() and not any(dest.parent.iterdir()):
                    dest.parent.rmdir()
            except OSError:
                pass

        restored_tags = 0
        for snap in session.tag_snapshots:
            self._restore_file_tags(snap)
            restored_tags += 1

        session.rolled_back = True
        session_path.write_text(json.dumps(session.model_dump(), indent=2), encoding="utf-8")
        return {
            "session_id": session_id,
            "restored_moves": restored_moves,
            "restored_tags": restored_tags,
            "already_rolled_back": False,
        }

    async def rollback_session(self, session_id: str) -> dict[str, int | str | bool]:
        return await asyncio.to_thread(self._rollback_sync, session_id)
