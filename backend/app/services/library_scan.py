import asyncio
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

import mutagen

from app.core.logging import get_logger
from app.domain.models import Album, LibraryHealthIssue, MusicFile

logger = get_logger(__name__)

AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".m4a", ".ogg"}
COMMON_COVER_NAMES = ["cover.jpg", "cover.png", "folder.jpg", "folder.png", "front.jpg", "front.png"]
_DISC_FOLDER_RE = re.compile(r"^(?:cd|disc|disk)\s*0*(\d+)$", re.IGNORECASE)
_TRACK_PREFIX_RE = re.compile(r"^(?:(\d+)\s*[-._]\s*)?(\d{1,3})\s*[-._\s]+")


def sanitize_str(val: Any) -> Any:
    if not isinstance(val, str):
        return val
    try:
        return val.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    except Exception:
        return str(val)


def _parse_int_prefix(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).split("/")[0].strip()
    return int(text) if text.isdigit() else None


def _parse_filename_track_disc(filename: str) -> tuple[int | None, int | None]:
    match = _TRACK_PREFIX_RE.match(filename)
    if not match:
        return None, None
    disc_num = int(match.group(1)) if match.group(1) else None
    track_num = int(match.group(2)) if match.group(2) else None
    return disc_num, track_num


def _find_local_cover(root_path: Path, files: list[str]) -> Path | None:
    lower_map = {f.lower(): f for f in files}
    for cover_name in COMMON_COVER_NAMES:
        if cover_name in lower_map:
            return root_path / lower_map[cover_name]
    return None


def _extract_mbid(file_path: Path) -> str | None:
    ext = file_path.suffix.lower()
    try:
        if ext == ".mp3":
            from mutagen.id3 import ID3

            tags = ID3(str(file_path))
            for frame in tags.getall("TXXX"):
                desc = frame.desc.lower()
                if "musicbrainz" in desc and any(t in desc for t in ("albumid", "release id", "album id")):
                    return str(frame.text[0]) if frame.text else None
        else:
            audio = mutagen.File(str(file_path))
            if audio and getattr(audio, "tags", None):
                for k_obj in audio.tags:
                    key = str(k_obj[0]) if isinstance(k_obj, tuple) else str(k_obj)
                    k_lower = key.lower()
                    if "musicbrainz" in k_lower and any(
                        t in k_lower for t in ("albumid", "release id", "album id")
                    ):
                        val = audio.tags[k_obj]
                        if isinstance(val, list) and val:
                            item = val[0]
                            return item.decode("utf-8", "replace") if isinstance(item, bytes) else str(item)
                        return str(val)
    except Exception:
        return None
    return None


class LibraryScanService:
    """Scans local directories for albums, multi-disc structures, samplers, and health issues."""

    def _scan_directory_sync(self, input_path: Path, progress_cb: Any = None) -> list[Album]:
        # Group folders: merge CD1/CD2 subfolders into their parent album folder
        grouped_folders: dict[Path, list[tuple[Path, list[str], int | None]]] = {}

        for root, _, files in os.walk(input_path):
            audio_files = [f for f in files if Path(f).suffix.lower() in AUDIO_EXTENSIONS]
            if not audio_files:
                continue

            root_path = Path(root)
            disc_match = _DISC_FOLDER_RE.match(root_path.name)
            if disc_match and root_path.parent != input_path.parent:
                album_root = root_path.parent
                folder_disc = int(disc_match.group(1))
            else:
                album_root = root_path
                folder_disc = None

            grouped_folders.setdefault(album_root, []).append((root_path, files, folder_disc))

        albums: list[Album] = []
        total_groups = len(grouped_folders)

        for idx, (album_root, entries) in enumerate(grouped_folders.items(), start=1):
            album_files: list[MusicFile] = []
            artists: list[str] = []
            album_artists: list[str] = []
            albums_titles: list[str] = []
            years: list[int] = []
            local_cover: Path | None = None
            disc_numbers_seen: set[int] = set()

            for folder_path, files, folder_disc in entries:
                if folder_disc:
                    disc_numbers_seen.add(folder_disc)
                if not local_cover:
                    local_cover = _find_local_cover(folder_path, files)

                audio_files = [f for f in files if Path(f).suffix.lower() in AUDIO_EXTENSIONS]
                for file in audio_files:
                    file_path = folder_path / file
                    stat = file_path.stat()

                    title: str | None = None
                    artist: str | None = None
                    album_artist: str | None = None
                    album_name: str | None = None
                    year: int | None = None
                    track_num: int | None = None
                    disc_num: int | None = folder_disc
                    duration: float | None = None

                    try:
                        easy = mutagen.File(file_path, easy=True)
                        if easy:
                            title = easy.get("title", [None])[0]
                            artist = easy.get("artist", [None])[0]
                            album_artist = easy.get("albumartist", [None])[0]
                            album_name = easy.get("album", [None])[0]
                            date = easy.get("date", [None])[0]
                            if date and str(date)[:4].isdigit():
                                year = int(str(date)[:4])
                            track_num = _parse_int_prefix(easy.get("tracknumber", [None])[0])
                            parsed_disc = _parse_int_prefix(easy.get("discnumber", [None])[0])
                            if parsed_disc:
                                disc_num = parsed_disc
                            if getattr(easy, "info", None) and getattr(easy.info, "length", None):
                                duration = float(easy.info.length)
                    except Exception as exc:
                        logger.warning("Metadata read error", file=str(file_path), error=str(exc))

                    if track_num is None or disc_num is None:
                        fn_disc, fn_track = _parse_filename_track_disc(file)
                        if track_num is None:
                            track_num = fn_track
                        if disc_num is None:
                            disc_num = fn_disc

                    if disc_num:
                        disc_numbers_seen.add(disc_num)
                    if artist:
                        artists.append(artist)
                    if album_artist:
                        album_artists.append(album_artist)
                    if album_name:
                        albums_titles.append(album_name)
                    if year:
                        years.append(year)

                    mb_release_id = _extract_mbid(file_path)
                    album_files.append(
                        MusicFile(
                            filename=sanitize_str(file),
                            path=Path(sanitize_str(str(file_path))),
                            extension=file_path.suffix.lower(),
                            size_bytes=stat.st_size,
                            title=sanitize_str(title),
                            artist=sanitize_str(artist),
                            album=sanitize_str(album_name),
                            year=year,
                            track_number=track_num,
                            disc_number=disc_num,
                            duration_seconds=duration,
                            extended_tags={"musicbrainz_albumid": sanitize_str(mb_release_id)}
                            if mb_release_id
                            else {},
                        )
                    )

            # Check parent folder for cover if multi-disc subfolder didn't have one
            if not local_cover and album_root.exists():
                try:
                    parent_files = [p.name for p in album_root.iterdir() if p.is_file()]
                    local_cover = _find_local_cover(album_root, parent_files)
                except OSError:
                    pass

            # Sort files naturally by disc, track, filename
            album_files.sort(
                key=lambda f: (f.disc_number or 1, f.track_number or 9999, f.filename.lower())
            )

            def most_common(items: list[Any]) -> Any:
                return Counter(items).most_common(1)[0][0] if items else None

            unique_artists = {a.strip().lower() for a in artists if a and a.strip()}
            detected_album_artist = most_common(album_artists)
            is_sampler = False

            if detected_album_artist:
                detected_artist = detected_album_artist
                if detected_album_artist.lower() in {"various artists", "va", "sampler"}:
                    is_sampler = True
            elif len(unique_artists) > 3:
                detected_artist = "Various Artists"
                is_sampler = True
            else:
                detected_artist = most_common(artists)

            detected_title = most_common(albums_titles)
            detected_year = most_common(years)

            folder_name = album_root.name
            if not detected_artist or not detected_title:
                year_match = re.search(r"\((\d{4})\)\s*$", folder_name)
                clean_folder = folder_name
                if year_match:
                    if not detected_year:
                        detected_year = int(year_match.group(1))
                    clean_folder = folder_name[: year_match.start()].strip(" -")

                parts = clean_folder.split(" - ")
                if not detected_artist:
                    detected_artist = parts[0].strip() if len(parts) > 1 else "Unknown Artist"
                if not detected_title:
                    detected_title = parts[1].strip() if len(parts) > 1 else clean_folder

            mb_ids = [
                f.extended_tags.get("musicbrainz_albumid")
                for f in album_files
                if f.extended_tags.get("musicbrainz_albumid")
            ]
            consensus_mbid = (
                mb_ids[0] if mb_ids and len(mb_ids) == len(album_files) and len(set(mb_ids)) == 1 else None
            )

            albums.append(
                Album(
                    id=sanitize_str(str(album_root)),
                    title=sanitize_str(detected_title) or "Unknown Album",
                    artist=sanitize_str(detected_artist) or "Unknown Artist",
                    year=detected_year,
                    path=Path(sanitize_str(str(album_root))),
                    files=album_files,
                    status="Match" if consensus_mbid else "Pending",
                    mb_release_id=sanitize_str(consensus_mbid) if consensus_mbid else None,
                    local_cover_path=Path(sanitize_str(str(local_cover))) if local_cover else None,
                    is_sampler=is_sampler,
                    disc_count=max(1, len(disc_numbers_seen)),
                )
            )
            if progress_cb:
                progress_cb(idx, total_groups, album_root.name)

        return albums

    async def scan_directory(self, input_path: Path, progress_cb: Any = None) -> list[Album]:
        return await asyncio.to_thread(self._scan_directory_sync, input_path, progress_cb)

    def _scan_health_sync(self, input_path: Path) -> list[LibraryHealthIssue]:
        issues: list[LibraryHealthIssue] = []

        for root, _, files in os.walk(input_path):
            audio_files = [f for f in files if Path(f).suffix.lower() in AUDIO_EXTENSIONS]
            if not audio_files:
                continue

            root_path = Path(root)
            local_cover = _find_local_cover(root_path, files)
            has_cover = local_cover is not None
            has_mbid = False
            found_mbid: str | None = None

            for f_name in audio_files:
                sample_file = root_path / f_name
                if not has_mbid:
                    mbid = _extract_mbid(sample_file)
                    if mbid:
                        has_mbid = True
                        found_mbid = mbid

                if not has_cover:
                    try:
                        audio = mutagen.File(str(sample_file))
                        if audio is not None and (
                            getattr(audio, "pictures", None)
                            or (
                                getattr(audio, "tags", None)
                                and (
                                    any(str(k).startswith("APIC") for k in audio.tags)
                                    or "covr" in audio.tags
                                    or "metadata_block_picture" in audio.tags
                                )
                            )
                        ):
                            has_cover = True
                    except Exception:
                        pass

                if has_mbid and has_cover:
                    break

            folder_str = sanitize_str(str(root_path))
            cover_endpoint = f"/api/v1/library-cover?path={quote(folder_str)}" if has_cover else None
            issues.append(
                LibraryHealthIssue(
                    folder_path=folder_str,
                    missing_cover=not has_cover,
                    missing_mbid=not has_mbid,
                    track_count=len(audio_files),
                    found_mbid=sanitize_str(found_mbid) if found_mbid else None,
                    has_cover=has_cover,
                    cover_endpoint=cover_endpoint,
                )
            )

        return issues

    async def scan_library_health(self, input_path: Path) -> list[LibraryHealthIssue]:
        return await asyncio.to_thread(self._scan_health_sync, input_path)

    def _extract_cover_bytes_sync(self, folder_path: Path) -> tuple[bytes, str] | None:
        if not folder_path.exists() or not folder_path.is_dir():
            return None

        files = [p.name for p in folder_path.iterdir() if p.is_file()]
        local_cover = _find_local_cover(folder_path, files)
        if local_cover:
            ext = local_cover.suffix.lower()
            mime = "image/png" if ext == ".png" else "image/jpeg"
            return local_cover.read_bytes(), mime

        for f_name in files:
            if Path(f_name).suffix.lower() not in AUDIO_EXTENSIONS:
                continue
            try:
                audio = mutagen.File(str(folder_path / f_name))
                if not audio:
                    continue
                if getattr(audio, "pictures", None):
                    pic = audio.pictures[0]
                    return pic.data, getattr(pic, "mime", "image/jpeg")
                if getattr(audio, "tags", None):
                    for key, frame in audio.tags.items():
                        if str(key).startswith("APIC"):
                            return frame.data, getattr(frame, "mime", "image/jpeg")
                    if "covr" in audio.tags and audio.tags["covr"]:
                        return bytes(audio.tags["covr"][0]), "image/jpeg"
            except Exception:
                continue
        return None

    async def extract_cover_bytes(self, folder_path: Path) -> tuple[bytes, str] | None:
        return await asyncio.to_thread(self._extract_cover_bytes_sync, folder_path)
