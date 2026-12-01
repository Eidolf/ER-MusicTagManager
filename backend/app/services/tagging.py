import asyncio
import base64
from difflib import SequenceMatcher
from typing import Any

import httpx
import mutagen
from mutagen.easyid3 import EasyID3

from app.core.logging import get_logger
from app.core.security import validate_file_path
from app.domain.models import Album, MusicFile, OperationOptions
from app.services.undo import UndoService

logger = get_logger(__name__)


def detect_image_mime(data: bytes) -> str:
    """Detect image MIME type from magic bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif"
    return "image/jpeg"


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return "".join(ch for ch in value.lower() if ch.isalnum() or ch.isspace()).strip()


def match_files_to_tracks(
    files: list[MusicFile], tracks_metadata: list[dict[str, str]]
) -> dict[int, dict[str, str]]:
    """
    Match local files to MusicBrainz tracks by (disc, track), title similarity,
    duration proximity, and finally positional fallback.
    """
    if not tracks_metadata:
        return {}

    matched: dict[int, dict[str, str]] = {}
    used_tracks: set[int] = set()

    # Pass 1: Exact (disc_number, track_number) match
    for f_idx, f in enumerate(files):
        if f.track_number is None:
            continue
        f_disc = f.disc_number or 1
        for t_idx, tm in enumerate(tracks_metadata):
            if t_idx in used_tracks:
                continue
            t_disc = int(tm.get("discnumber", 1)) if str(tm.get("discnumber", "1")).isdigit() else 1
            t_num_str = str(tm.get("tracknumber", ""))
            t_num = int(t_num_str) if t_num_str.isdigit() else None
            if t_num is not None and f_disc == t_disc and f.track_number == t_num:
                matched[f_idx] = tm
                used_tracks.add(t_idx)
                break

    # Pass 2: Title similarity + duration proximity for remaining files
    for f_idx, f in enumerate(files):
        if f_idx in matched:
            continue
        f_title = _normalize_text(f.title or f.filename)
        best_t_idx: int | None = None
        best_score = 0.0

        for t_idx, tm in enumerate(tracks_metadata):
            if t_idx in used_tracks:
                continue
            t_title = _normalize_text(tm.get("title"))
            sim = SequenceMatcher(None, f_title, t_title).ratio() if f_title and t_title else 0.0

            dur_bonus = 0.0
            if f.duration_seconds and tm.get("length_ms", "").isdigit():
                t_sec = int(tm["length_ms"]) / 1000.0
                diff = abs(f.duration_seconds - t_sec)
                if diff <= 3.0:
                    dur_bonus = 0.25
                elif diff <= 8.0:
                    dur_bonus = 0.1

            score = sim + dur_bonus
            if score > best_score and score >= 0.55:
                best_score = score
                best_t_idx = t_idx

        if best_t_idx is not None:
            matched[f_idx] = tracks_metadata[best_t_idx]
            used_tracks.add(best_t_idx)

    # Pass 3: Positional fallback for any still-unmatched files when counts align
    remaining_tracks = [t_idx for t_idx in range(len(tracks_metadata)) if t_idx not in used_tracks]
    for f_idx in range(len(files)):
        if f_idx not in matched and remaining_tracks:
            t_idx = remaining_tracks.pop(0)
            matched[f_idx] = tracks_metadata[t_idx]
            used_tracks.add(t_idx)

    return matched


class TaggingService:
    def __init__(self, undo_service: UndoService | None = None) -> None:
        self.undo_service = undo_service or UndoService()

    async def download_cover_art(self, url: str) -> bytes | None:
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return resp.content
        except Exception as exc:
            logger.error("Failed to download cover art", url=url, error=str(exc))
        return None

    def _tag_mp3_file(
        self,
        file: MusicFile,
        album: Album,
        write_metadata: dict[str, str],
        cover_data: bytes | None,
        force_cover_replace: bool,
    ) -> None:
        from mutagen.id3 import APIC, ID3, TCOP, TPUB, TSRC, TXXX, UFID

        try:
            audio = EasyID3(file.path)
        except mutagen.id3.ID3NoHeaderError:
            audio = EasyID3()
            audio.save(file.path, v2_version=3)

        audio["artist"] = write_metadata.get("artist") or album.artist
        audio["album"] = album.title
        if "albumartist" in write_metadata:
            audio["albumartist"] = write_metadata["albumartist"]
        if "title" in write_metadata:
            audio["title"] = write_metadata["title"]
        if album.year:
            audio["date"] = str(album.year)
        if "tracknumber" in write_metadata:
            total = write_metadata.get("totaltracks")
            audio["tracknumber"] = (
                f"{write_metadata['tracknumber']}/{total}" if total else write_metadata["tracknumber"]
            )
        if "discnumber" in write_metadata:
            total_discs = write_metadata.get("totaldiscs")
            audio["discnumber"] = (
                f"{write_metadata['discnumber']}/{total_discs}"
                if total_discs
                else write_metadata["discnumber"]
            )
        audio.save(v2_version=3)

        tags = ID3(file.path)
        skip_keys = {
            "title",
            "artist",
            "album",
            "albumartist",
            "year",
            "date",
            "genre",
            "organization",
            "composer",
            "tracknumber",
            "totaltracks",
            "discnumber",
            "totaldiscs",
            "length_ms",
        }
        frame_map = {
            "label": "TPUB",
            "copyright": "TCOP",
            "barcode": "TXXX:BARCODE",
            "asin": "TXXX:ASIN",
            "catalognumber": "TXXX:CATALOGNUMBER",
            "isrc": "TSRC",
            "musicbrainz_recordingid": "UFID:https://musicbrainz.org",
            "musicbrainz_trackid": "TXXX:MusicBrainz Release Track Id",
            "musicbrainz_albumid": "TXXX:MusicBrainz Release Id",
            "script": "TXXX:SCRIPT",
            "originalyear": "TXXX:ORIGINALYEAR",
            "releasecountry": "TXXX:RELEASECOUNTRY",
            "releasestatus": "TXXX:RELEASESTATUS",
            "releasetype": "TXXX:RELEASETYPE",
            "artists": "TXXX:ARTISTS",
            "artistsort": "TXXX:ARTISTSORT",
        }

        for k, v in write_metadata.items():
            if k in skip_keys or not v:
                continue
            frame_id = frame_map.get(k, f"TXXX:{k.upper()}")
            if frame_id.startswith("TXXX:"):
                desc = frame_id.split(":", 1)[1]
                tags.delall(f"TXXX:{desc}")
                tags.add(TXXX(encoding=3, desc=desc, text=[str(v)]))
            elif frame_id.startswith("UFID:"):
                owner = frame_id.split(":", 1)[1]
                tags.delall(f"UFID:{owner}")
                tags.add(UFID(owner=owner, data=str(v).encode("utf-8")))
            elif frame_id == "TPUB":
                tags.delall("TPUB")
                tags.add(TPUB(encoding=3, text=[str(v)]))
            elif frame_id == "TCOP":
                tags.delall("TCOP")
                tags.add(TCOP(encoding=3, text=[str(v)]))
            elif frame_id == "TSRC":
                tags.delall("TSRC")
                tags.add(TSRC(encoding=3, text=[str(v)]))

        if cover_data:
            apic_keys = [key for key in tags if key.startswith("APIC")]
            if not apic_keys or force_cover_replace:
                # Replace only front cover (type 3) or Cover desc, preserving extra booklet/back images
                for key in list(apic_keys):
                    frame = tags.get(key)
                    if getattr(frame, "type", 3) == 3:
                        del tags[key]
                mime = detect_image_mime(cover_data)
                tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover_data))

        tags.save(v2_version=3)

    def _tag_vorbis_file(
        self,
        file: MusicFile,
        album: Album,
        write_metadata: dict[str, str],
        cover_data: bytes | None,
        force_cover_replace: bool,
    ) -> None:
        audio = mutagen.File(file.path)
        if not audio:
            return

        audio["artist"] = write_metadata.get("artist") or album.artist
        audio["album"] = album.title
        if "title" in write_metadata:
            audio["title"] = write_metadata["title"]
        if album.year:
            audio["date"] = str(album.year)

        for k, v in write_metadata.items():
            if k == "length_ms" or not v:
                continue
            audio[k] = str(v)

        if cover_data:
            from mutagen.flac import Picture

            pic = Picture()
            pic.type = 3
            pic.mime = detect_image_mime(cover_data)
            pic.desc = "Cover"
            pic.data = cover_data

            if file.extension == ".flac" and hasattr(audio, "add_picture"):
                existing = getattr(audio, "pictures", [])
                if not existing or force_cover_replace:
                    if hasattr(audio, "clear_pictures"):
                        audio.clear_pictures()
                    audio.add_picture(pic)
            elif file.extension == ".ogg":
                existing_mbp = audio.get("metadata_block_picture", [])
                if not existing_mbp or force_cover_replace:
                    encoded = base64.b64encode(pic.write()).decode("ascii")
                    audio["metadata_block_picture"] = [encoded]

        audio.save()

    def _tag_m4a_file(
        self,
        file: MusicFile,
        album: Album,
        write_metadata: dict[str, str],
        cover_data: bytes | None,
        force_cover_replace: bool,
    ) -> None:
        from mutagen.mp4 import MP4, MP4Cover

        audio = MP4(file.path)
        audio["\xa9ART"] = [write_metadata.get("artist") or album.artist]
        audio["\xa9alb"] = [album.title]
        if "albumartist" in write_metadata:
            audio["aART"] = [write_metadata["albumartist"]]
        if "title" in write_metadata:
            audio["\xa9nam"] = [write_metadata["title"]]
        if album.year:
            audio["\xa9day"] = [str(album.year)]

        if "tracknumber" in write_metadata and write_metadata["tracknumber"].isdigit():
            tr = int(write_metadata["tracknumber"])
            tot = int(write_metadata["totaltracks"]) if write_metadata.get("totaltracks", "").isdigit() else 0
            audio["trkn"] = [(tr, tot)]
        if "discnumber" in write_metadata and write_metadata["discnumber"].isdigit():
            dn = int(write_metadata["discnumber"])
            td = int(write_metadata["totaldiscs"]) if write_metadata.get("totaldiscs", "").isdigit() else 0
            audio["disk"] = [(dn, td)]

        if mbid := write_metadata.get("musicbrainz_albumid"):
            audio["----:com.apple.iTunes:MusicBrainz Album Id"] = [mbid.encode("utf-8")]
        if rec_id := write_metadata.get("musicbrainz_recordingid"):
            audio["----:com.apple.iTunes:MusicBrainz Track Id"] = [rec_id.encode("utf-8")]

        if cover_data and ("covr" not in audio or force_cover_replace):
            mime = detect_image_mime(cover_data)
            fmt = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
            audio["covr"] = [MP4Cover(cover_data, imageformat=fmt)]

        audio.save()

    def _tag_file_sync(
        self,
        file: MusicFile,
        album: Album,
        write_metadata: dict[str, str],
        cover_data: bytes | None,
        force_cover_replace: bool,
    ) -> None:
        validate_file_path(file.path, must_exist=True)
        if file.extension == ".mp3":
            self._tag_mp3_file(file, album, write_metadata, cover_data, force_cover_replace)
        elif file.extension in {".flac", ".ogg"}:
            self._tag_vorbis_file(file, album, write_metadata, cover_data, force_cover_replace)
        elif file.extension == ".m4a":
            self._tag_m4a_file(file, album, write_metadata, cover_data, force_cover_replace)
        elif file.extension == ".wav":
            msg = f"WAV tagging not supported; skipped {file.filename}"
            logger.warning(msg)
            if msg not in album.warnings:
                album.warnings.append(msg)
            return
        else:
            return

        file.artist = write_metadata.get("artist") or album.artist
        file.album = album.title
        file.year = album.year
        if "title" in write_metadata:
            file.title = write_metadata["title"]
        if write_metadata.get("tracknumber", "").isdigit():
            file.track_number = int(write_metadata["tracknumber"])
        if write_metadata.get("discnumber", "").isdigit():
            file.disc_number = int(write_metadata["discnumber"])
        file.extended_tags = write_metadata.copy()

    async def tag_album(self, album: Album, options: OperationOptions | None = None) -> Album:
        """Write metadata and cover art to all supported audio files in the album."""
        opts = options or OperationOptions()
        if opts.dry_run:
            return album

        cover_data: bytes | None = None
        force_cover_replace = bool(album.cover_override_url) or opts.overwrite_existing

        if album.cover_override_url:
            cover_data = await self.download_cover_art(album.cover_override_url)
        elif album.local_cover_path and album.local_cover_path.exists():
            try:
                validate_file_path(album.local_cover_path, must_exist=True)
                cover_data = await asyncio.to_thread(album.local_cover_path.read_bytes)
            except Exception as exc:
                logger.error("Failed to read local cover", path=str(album.local_cover_path), error=str(exc))
        elif album.cover_art_url:
            cover_data = await self.download_cover_art(album.cover_art_url)

        track_map = match_files_to_tracks(album.files, album.tracks_metadata)

        for idx, file in enumerate(album.files):
            write_metadata = (album.extended_metadata or {}).copy()
            if idx in track_map:
                write_metadata.update(track_map[idx])

            try:
                await asyncio.to_thread(
                    self._tag_file_sync,
                    file,
                    album,
                    write_metadata,
                    cover_data,
                    force_cover_replace,
                )
            except Exception as exc:
                logger.error("Failed to tag file", filename=file.filename, error=str(exc))
                album.warnings.append(f"Tagging error ({file.filename}): {exc}")

        return album

    async def tag_all(
        self,
        albums: list[Album],
        options: OperationOptions | None = None,
        progress_cb: Any = None,
    ) -> list[Album]:
        opts = options or OperationOptions()
        matched_albums = [a for a in albums if a.status == "Match"]

        if not opts.dry_run and matched_albums:
            all_files = [f for a in matched_albums for f in a.files]
            snapshots = self.undo_service.snapshot_files(all_files)
            self.undo_service.create_session("tag", tag_snapshots=snapshots)

        total = len(matched_albums)
        for idx, album in enumerate(matched_albums, start=1):
            await self.tag_album(album, options=opts)
            if progress_cb:
                progress_cb(idx, total, album.title)
        return albums
