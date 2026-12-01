import asyncio
import re
import time
from typing import Any

import httpx

from app.core.logging import get_logger
from app.core.settings import settings
from app.domain.models import Album, MatchBreakdown
from app.services.cache import LocalJsonCache

logger = get_logger(__name__)

_LUCENE_SPECIAL_RE = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


def escape_lucene(value: str) -> str:
    """Escape Lucene special characters so arbitrary artist/album names don't break queries."""
    return _LUCENE_SPECIAL_RE.sub(r"\\\1", value.strip())


def format_artist_credits(credits: list[dict[str, Any]]) -> str:
    """Join full MusicBrainz artist-credit list preserving joinphrases."""
    if not credits:
        return ""
    parts: list[str] = []
    for entry in credits:
        name = entry.get("name") or entry.get("artist", {}).get("name", "")
        joinphrase = entry.get("joinphrase", "")
        if name:
            parts.append(f"{name}{joinphrase}")
    return "".join(parts).strip()


class IdentificationService:
    BASE_URL = "https://musicbrainz.org/ws/2"
    _rate_lock: asyncio.Lock | None = None
    _last_request_ts: float = 0.0

    def __init__(self, cache: LocalJsonCache | None = None) -> None:
        self.user_agent = settings.MUSICBRAINZ_USER_AGENT
        self.cache = cache or LocalJsonCache()

    @classmethod
    def _get_rate_lock(cls) -> asyncio.Lock:
        if cls._rate_lock is None:
            cls._rate_lock = asyncio.Lock()
        return cls._rate_lock

    async def _throttle(self) -> None:
        """Enforce MusicBrainz 1 request/second rate limit globally across tasks."""
        lock = self._get_rate_lock()
        async with lock:
            now = time.monotonic()
            elapsed = now - IdentificationService._last_request_ts
            wait_for = settings.MUSICBRAINZ_RATE_LIMIT_SECONDS - elapsed
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            IdentificationService._last_request_ts = time.monotonic()

    async def _request_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        params: dict[str, Any] | None = None,
        max_retries: int = 3,
    ) -> httpx.Response | None:
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        backoff = 1.5
        for attempt in range(max_retries + 1):
            await self._throttle()
            try:
                response = await client.get(url, params=params, headers=headers)
                if response.status_code in {429, 503} and attempt < max_retries:
                    logger.warning(
                        "MusicBrainz rate-limited response, retrying",
                        status_code=response.status_code,
                        attempt=attempt + 1,
                        backoff=backoff,
                    )
                    await asyncio.sleep(backoff)
                    backoff *= 2
                    continue
                return response
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                if attempt < max_retries:
                    logger.warning(
                        "MusicBrainz network error, retrying",
                        error=str(exc),
                        attempt=attempt + 1,
                        backoff=backoff,
                    )
                    await asyncio.sleep(backoff)
                    backoff *= 2
                else:
                    logger.error("MusicBrainz request failed after retries", error=str(exc))
                    raise
        return None

    async def search_releases(self, artist: str, release: str, limit: int = 50) -> list[dict[str, Any]]:
        """Search MusicBrainz releases with escaped Lucene query and local cache."""
        cache_key = f"{artist.lower()}|{release.lower()}|{limit}"
        cached = self.cache.get("mb_search", cache_key)
        if isinstance(cached, list):
            return cached

        query_parts = []
        if artist.strip():
            query_parts.append(f'artist:"{escape_lucene(artist)}"')
        if release.strip():
            query_parts.append(f'release:"{escape_lucene(release)}"')
        if not query_parts:
            return []

        params = {"query": " AND ".join(query_parts), "fmt": "json", "limit": limit}
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                response = await self._request_with_retry(client, f"{self.BASE_URL}/release", params=params)
                if response and response.status_code == 200:
                    releases: list[dict[str, Any]] = response.json().get("releases", [])
                    self.cache.set("mb_search", cache_key, releases)
                    return releases
            except Exception as exc:
                logger.error("Search failed", error=str(exc))
        return []

    async def _fetch_release_details(
        self, client: httpx.AsyncClient, mb_release_id: str
    ) -> dict[str, Any] | None:
        cached = self.cache.get("mb_release", mb_release_id)
        if isinstance(cached, dict):
            return cached

        lookup_params = {
            "inc": "recordings+artist-credits+labels+isrcs+release-groups+url-rels+tags+genres",
            "fmt": "json",
        }
        response = await self._request_with_retry(
            client, f"{self.BASE_URL}/release/{mb_release_id}", params=lookup_params
        )
        if response and response.status_code == 200:
            details: dict[str, Any] = response.json()
            self.cache.set("mb_release", mb_release_id, details)
            return details
        return None

    def compute_confidence(
        self,
        album: Album,
        release: dict[str, Any],
        details: dict[str, Any] | None = None,
    ) -> MatchBreakdown:
        """Compute transparent 0-100 confidence score for a MusicBrainz release candidate."""
        reasons: list[str] = []

        raw_mb_score = int(release.get("score", 100))
        mb_score = round((min(max(raw_mb_score, 0), 100) / 100) * 40)
        reasons.append(f"MB Search Score: {raw_mb_score}% ({mb_score}/40)")

        file_count = len(album.files)
        track_count = int(release.get("track-count", 0))
        if not track_count and details and "media" in details:
            track_count = sum(int(m.get("track-count", 0)) for m in details["media"])

        if file_count > 0 and track_count > 0:
            diff = abs(track_count - file_count)
            if diff == 0:
                track_count_score = 30
                reasons.append(f"Exact track count match: {file_count} (30/30)")
            elif diff == 1:
                track_count_score = 15
                reasons.append(f"Track count off by 1: {file_count} vs {track_count} (15/30)")
            elif diff <= 3:
                track_count_score = 5
                reasons.append(f"Track count diff {diff}: {file_count} vs {track_count} (5/30)")
            else:
                track_count_score = 0
                reasons.append(f"Large track count mismatch: {file_count} vs {track_count} (0/30)")
        else:
            track_count_score = 10
            reasons.append("Track count unavailable (10/30)")

        duration_score = 0
        local_durations = [f.duration_seconds for f in album.files if f.duration_seconds]
        if local_durations and details and "media" in details:
            mb_durations: list[float] = []
            for medium in details["media"]:
                for tr in medium.get("tracks", []):
                    length_ms = tr.get("length") or tr.get("recording", {}).get("length")
                    if length_ms:
                        mb_durations.append(float(length_ms) / 1000.0)
            if mb_durations and len(local_durations) == len(mb_durations):
                avg_diff = sum(abs(a - b) for a, b in zip(local_durations, mb_durations, strict=False)) / len(
                    local_durations
                )
                if avg_diff <= 3.0:
                    duration_score = 15
                    reasons.append(f"Track durations match within {avg_diff:.1f}s (15/15)")
                elif avg_diff <= 10.0:
                    duration_score = 8
                    reasons.append(f"Track durations close ({avg_diff:.1f}s avg diff) (8/15)")
                else:
                    reasons.append(f"Track durations diverge ({avg_diff:.1f}s avg diff) (0/15)")
            else:
                duration_score = 7
                reasons.append("Duration comparison partial (7/15)")
        else:
            duration_score = 7
            reasons.append("Durations not compared (7/15)")

        rel_status = (details or release).get("status", "")
        if rel_status == "Official":
            status_score = 10
            reasons.append("Official release (10/10)")
        elif not rel_status:
            status_score = 5
            reasons.append("Release status unspecified (5/10)")
        else:
            status_score = 0
            reasons.append(f"Non-official status: {rel_status} (0/10)")

        has_cover = bool(release.get("cover-art-archive", {}).get("front", False))
        format_score = 5 if has_cover else 2
        if has_cover:
            reasons.append("Cover Art Archive available (5/5)")

        total = min(100, mb_score + track_count_score + duration_score + status_score + format_score)
        return MatchBreakdown(
            total_score=total,
            mb_score=mb_score,
            track_count_score=track_count_score,
            duration_score=duration_score,
            status_score=status_score,
            format_score=format_score,
            reasons=reasons,
        )

    async def resolve_release(self, album: Album, mb_release_id: str) -> Album:
        """Resolve an album using a specific MusicBrainz Release ID."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                details = await self._fetch_release_details(client, mb_release_id)
                if details:
                    album.mb_release_id = details.get("id")
                    album.title = details.get("title") or album.title

                    credited = format_artist_credits(details.get("artist-credit", []))
                    if credited:
                        album.artist = credited

                    self._parse_details_into_album(album, details)
                    breakdown = self.compute_confidence(album, {"score": 100}, details)
                    album.match_breakdown = breakdown
                    album.confidence_score = breakdown.total_score
                    album.status = "Match"
                    album.cover_art_url = f"https://coverartarchive.org/release/{album.mb_release_id}/front"
                else:
                    album.status = "API Error: Release lookup failed"
            except Exception as exc:
                logger.error("Resolve failed", mb_release_id=mb_release_id, error=str(exc))
                album.status = f"Error: {exc}"

        return album

    def _parse_details_into_album(self, album: Album, details: dict[str, Any]) -> None:
        """Parse MusicBrainz release details into Album model including multi-disc track data."""
        meta: dict[str, str] = {}

        meta["musicbrainz_albumid"] = details.get("id", "")
        meta["barcode"] = details.get("barcode") or ""
        meta["asin"] = details.get("asin") or ""
        meta["releasestatus"] = details.get("status") or ""
        meta["releasecountry"] = details.get("country") or ""

        if "text-representation" in details:
            meta["script"] = details["text-representation"].get("script") or ""

        if details.get("label-info"):
            li = details["label-info"][0]
            if li.get("label"):
                meta["label"] = li["label"].get("name", "")
            meta["catalognumber"] = li.get("catalog-number") or ""

        date_str = details.get("date") or ""
        if date_str and date_str[:4].isdigit():
            album.year = int(date_str[:4])
        meta["date"] = date_str
        meta["originaldate"] = date_str

        if "release-group" in details:
            rg = details["release-group"]
            meta["musicbrainz_releasegroupid"] = rg.get("id", "")
            meta["musicbrainz_primarytype"] = rg.get("primary-type") or ""
            meta["releasetype"] = rg.get("primary-type") or ""
            first_date = rg.get("first-release-date") or ""
            if first_date:
                meta["originalyear"] = first_date[:4]
                meta["originaldate"] = first_date

        if details.get("artist-credit"):
            ac_list = details["artist-credit"]
            ac = ac_list[0]
            if "artist" in ac:
                meta["musicbrainz_artistid"] = ac["artist"].get("id", "")
                meta["musicbrainz_albumartistid"] = ac["artist"].get("id", "")
            full_credit = format_artist_credits(ac_list)
            if full_credit:
                meta["albumartist"] = full_credit
            artists_sort = [item["artist"]["sort-name"] for item in ac_list if "artist" in item]
            meta["artistsort"] = "; ".join(artists_sort)
            artists = [item["artist"]["name"] for item in ac_list if "artist" in item]
            meta["artists"] = "; ".join(artists)

        if "tags" in details:
            tags = [t["name"] for t in details["tags"]]
            meta["genre"] = "; ".join(tags)
            meta["tags"] = "; ".join(tags)

        if "genres" in details:
            genres = [g["name"] for g in details["genres"]]
            if genres:
                meta["genre"] = "; ".join(genres)

        if "media" in details:
            tracks_data: list[dict[str, str]] = []
            total_discs = len(details["media"])
            album.disc_count = total_discs
            meta["totaldiscs"] = str(total_discs)

            for current_disc, medium in enumerate(details["media"], start=1):
                disc_num = str(medium.get("position", current_disc))
                disc_total_tracks = str(medium.get("track-count", len(medium.get("tracks", []))))
                if current_disc == 1:
                    meta["media"] = medium.get("format") or ""
                    meta["discnumber"] = disc_num
                    meta["totaltracks"] = disc_total_tracks

                for idx, track in enumerate(medium.get("tracks", []), start=1):
                    t_meta: dict[str, str] = {
                        "musicbrainz_trackid": track.get("id", ""),
                        "title": track.get("title", ""),
                        "discnumber": disc_num,
                        "totaldiscs": str(total_discs),
                        "tracknumber": str(track.get("position") or track.get("number") or idx),
                        "totaltracks": disc_total_tracks,
                    }
                    track_artist = format_artist_credits(track.get("artist-credit", []))
                    if track_artist:
                        t_meta["artist"] = track_artist
                    if "recording" in track:
                        t_meta["musicbrainz_recordingid"] = track["recording"].get("id", "")
                    length_ms = track.get("length") or track.get("recording", {}).get("length")
                    if length_ms:
                        t_meta["length_ms"] = str(length_ms)
                    tracks_data.append(t_meta)

            album.tracks_metadata = tracks_data

        album.extended_metadata = {k: v for k, v in meta.items() if v}

    async def identify_album(
        self,
        album: Album,
        client: httpx.AsyncClient | None = None,
        min_confidence: int = 75,
        offline_mode: bool = False,
    ) -> Album:
        """Query MusicBrainz for the best matching release and compute confidence score."""
        if offline_mode:
            if album.artist and album.artist != "Unknown Artist" and album.title:
                album.status = "Match"
                album.confidence_score = 100
                album.match_breakdown = MatchBreakdown(
                    total_score=100,
                    reasons=["Offline mode: using existing local metadata"],
                )
            else:
                album.status = "Unclear"
                album.warnings.append("Offline mode: insufficient local metadata")
            return album

        if album.artist == "Unknown Artist" or not album.title:
            album.status = "Unclear"
            return album

        escaped_artist = escape_lucene(album.artist)
        escaped_title = escape_lucene(album.title)
        base_query = f'artist:"{escaped_artist}" AND release:"{escaped_title}"'
        queries = [f'{base_query} AND date:"{album.year}"', base_query] if album.year else [base_query]

        should_close = client is None
        active_client = client or httpx.AsyncClient(timeout=15.0)

        try:
            releases: list[dict[str, Any]] = []
            for query in queries:
                cache_key = f"id:{query}"
                cached = self.cache.get("mb_search", cache_key)
                if isinstance(cached, list):
                    releases = cached
                else:
                    params = {"query": query, "fmt": "json", "limit": 10}
                    response = await self._request_with_retry(active_client, f"{self.BASE_URL}/release", params=params)
                    if response is None:
                        album.status = "API Error: No Response"
                        return album
                    if response.status_code != 200:
                        logger.error("MusicBrainz API Error", status_code=response.status_code)
                        album.status = f"API Error: {response.status_code}"
                        return album
                    releases = response.json().get("releases", [])
                    self.cache.set("mb_search", cache_key, releases)

                if any(int(r.get("score", 0)) > 80 for r in releases):
                    break

            candidates = [r for r in releases if int(r.get("score", 0)) > 75]
            if not candidates:
                album.status = "NotFound"
                return album

            # Pre-rank using rough score + track count diff + official status
            file_count = len(album.files)

            def pre_rank(rel: dict[str, Any]) -> tuple[int, int, int, int]:
                tc = int(rel.get("track-count", 0))
                diff = abs(tc - file_count) if file_count else 0
                is_official = 1 if rel.get("status") == "Official" else 0
                has_cover = 1 if rel.get("cover-art-archive", {}).get("front", False) else 0
                return (diff, -is_official, -int(rel.get("score", 0)), -has_cover)

            candidates.sort(key=pre_rank)
            best_release = candidates[0]
            release_id = best_release.get("id")
            details = await self._fetch_release_details(active_client, release_id) if release_id else None

            breakdown = self.compute_confidence(album, best_release, details)
            album.match_breakdown = breakdown
            album.confidence_score = breakdown.total_score
            album.mb_release_id = release_id
            album.title = best_release.get("title") or album.title

            credited = format_artist_credits(
                (details or best_release).get("artist-credit", [])
            )
            if credited:
                album.artist = credited

            if details:
                self._parse_details_into_album(album, details)

            album.cover_art_url = f"https://coverartarchive.org/release/{album.mb_release_id}/front"
            if breakdown.total_score >= min_confidence:
                album.status = "Match"
            else:
                album.status = "Unclear"
                album.warnings.append(
                    f"Confidence {breakdown.total_score}% below threshold {min_confidence}%"
                )
        except Exception as exc:
            logger.error("Identification failed", album=album.title, error=str(exc))
            album.status = f"Error: {exc}"
        finally:
            if should_close:
                await active_client.aclose()

        return album

    async def identify_all(
        self,
        albums: list[Album],
        min_confidence: int = 75,
        offline_mode: bool = False,
        progress_cb: Any = None,
    ) -> list[Album]:
        """Identify albums sequentially/throttled to respect MusicBrainz rate limits."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            results: list[Album] = []
            total = len(albums)
            for idx, album in enumerate(albums, start=1):
                if album.mb_release_id and not offline_mode:
                    res = await self.resolve_release(album, album.mb_release_id)
                else:
                    res = await self.identify_album(
                        album,
                        client=client,
                        min_confidence=min_confidence,
                        offline_mode=offline_mode,
                    )
                results.append(res)
                if progress_cb:
                    progress_cb(idx, total, album.title)
            return results
