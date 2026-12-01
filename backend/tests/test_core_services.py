import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.security import validate_directory_path
from app.core.settings import settings
from app.domain.models import Album, MusicFile, OperationOptions
from app.services.identification import IdentificationService, escape_lucene, format_artist_credits
from app.services.organization import OrganizationService
from app.services.tagging import detect_image_mime, match_files_to_tracks
from app.services.undo import UndoService


def test_escape_lucene_special_chars() -> None:
    assert escape_lucene('AC/DC: Back & Forth (Live)') == r'AC\/DC\: Back \& Forth \(Live\)'


def test_format_artist_credits_preserves_joinphrases() -> None:
    credits = [
        {"name": "Artist A", "joinphrase": " feat. "},
        {"name": "Artist B", "joinphrase": ""},
    ]
    assert format_artist_credits(credits) == "Artist A feat. Artist B"


def test_detect_image_mime() -> None:
    assert detect_image_mime(b"\x89PNG\r\n\x1a\n...") == "image/png"
    assert detect_image_mime(b"\xff\xd8\xff\xe0...") == "image/jpeg"
    assert detect_image_mime(b"RIFF1234WEBP") == "image/webp"


def test_match_files_to_tracks_by_track_number_even_when_unsorted() -> None:
    files = [
        MusicFile(filename="02 - Two.mp3", path=Path("/tmp/02.mp3"), extension=".mp3", size_bytes=10, track_number=2),
        MusicFile(filename="01 - One.mp3", path=Path("/tmp/01.mp3"), extension=".mp3", size_bytes=10, track_number=1),
    ]
    tracks = [
        {"tracknumber": "1", "discnumber": "1", "title": "Track One"},
        {"tracknumber": "2", "discnumber": "1", "title": "Track Two"},
    ]
    matched = match_files_to_tracks(files, tracks)
    assert matched[0]["title"] == "Track Two"
    assert matched[1]["title"] == "Track One"


def test_confidence_score_penalizes_track_mismatch() -> None:
    svc = IdentificationService()
    album = Album(
        id="/tmp/alb",
        title="Test Album",
        artist="Test Artist",
        path=Path("/tmp/alb"),
        files=[
            MusicFile(filename=f"{i}.mp3", path=Path(f"/tmp/{i}.mp3"), extension=".mp3", size_bytes=10)
            for i in range(12)
        ],
    )
    good = svc.compute_confidence(album, {"score": 95, "track-count": 12, "status": "Official"})
    bad = svc.compute_confidence(album, {"score": 95, "track-count": 2, "status": "Bootleg"})
    assert good.total_score >= 80
    assert bad.total_score < 60


def test_safe_mode_copies_and_preserves_source_and_collisions(tmp_path: Path) -> None:
    src_dir = tmp_path / "in" / "Artist - Album"
    out_dir = tmp_path / "out"
    src_dir.mkdir(parents=True)
    src_file = src_dir / "01.mp3"
    src_file.write_bytes(b"audio-src")
    cue_file = src_dir / "album.cue"
    cue_file.write_text("REM GENRE Rock", encoding="utf-8")

    album = Album(
        id=str(src_dir),
        title="Album",
        artist="Artist",
        year=2020,
        path=src_dir,
        status="Match",
        files=[MusicFile(filename="01.mp3", path=src_file, extension=".mp3", size_bytes=9)],
    )

    undo = UndoService(journal_dir=tmp_path / "undo")
    org = OrganizationService(str(out_dir), undo_service=undo)
    opts = OperationOptions(safe_mode=True, copy_instead_of_move=True)

    result = asyncio.run(org.organize_all([album], options=opts))
    assert result["moved"] == 1
    assert src_file.exists()  # Safe Mode keeps source intact
    dest_file = out_dir / "Artist" / "Artist - Album (2020)" / "01.mp3"
    assert dest_file.exists()
    assert (out_dir / "Artist" / "Artist - Album (2020)" / "album.cue").exists()

    # Rollback removes copied files
    session_id = result["undo_session_id"]
    rollback = asyncio.run(undo.rollback_session(session_id))
    assert rollback["restored_moves"] >= 1
    assert not dest_file.exists()


def test_validate_directory_path_blocks_system_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ALLOWED_ROOTS", [])
    with pytest.raises(HTTPException):
        validate_directory_path("/etc", must_exist=True)
