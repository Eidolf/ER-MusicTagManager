import os
import signal
import threading
import time
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Query, Response
from pydantic import BaseModel

from app.core.logging import get_logger
from app.core.security import is_shutdown_allowed, validate_directory_path
from app.core.settings import settings
from app.domain.models import Album, JobStatus, LibraryHealthIssue, OperationOptions, UndoSession
from app.services.identification import IdentificationService
from app.services.jobs import job_manager
from app.services.library_scan import LibraryScanService
from app.services.organization import OrganizationService
from app.services.tagging import TaggingService
from app.services.undo import UndoService

logger = get_logger(__name__)
router = APIRouter()


class ScanRequest(BaseModel):
    input_path: str
    output_path: str = ""


class IdentifyRequest(BaseModel):
    albums: list[Album]
    options: OperationOptions = OperationOptions()


class TagRequest(BaseModel):
    albums: list[Album]
    options: OperationOptions = OperationOptions()


class OrganizeRequest(BaseModel):
    albums: list[Album]
    output_path: str
    options: OperationOptions = OperationOptions()


class LibraryScanRequest(BaseModel):
    input_path: str


class SearchReleaseRequest(BaseModel):
    artist: str
    album: str


class ResolveReleaseRequest(BaseModel):
    album: Album
    mb_release_id: str


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness_check() -> dict[str, str]:
    return {"status": "ready"}


@router.get("/config/defaults")
async def get_defaults() -> dict[str, Any]:
    return {
        "safe_mode_default": settings.SAFE_MODE_DEFAULT,
        "input_dir": str(settings.INPUT_DIR),
        "output_dir": str(settings.OUTPUT_DIR),
    }


@router.get("/connectivity/musicbrainz")
async def check_musicbrainz_connection() -> dict[str, str]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get("https://musicbrainz.org", follow_redirects=True)
            if resp.status_code in {200, 301, 302}:
                return {"status": "online", "message": "Connected to MusicBrainz"}
            return {"status": "offline", "message": f"Status Code: {resp.status_code}"}
    except Exception as exc:
        return {"status": "offline", "message": str(exc)}


@router.post("/scan")
async def scan_directory(request: ScanRequest) -> list[Album]:
    input_path = validate_directory_path(request.input_path, must_exist=True)
    service = LibraryScanService()
    return await service.scan_directory(input_path)


@router.post("/library-scan")
async def scan_library_health(request: LibraryScanRequest) -> list[LibraryHealthIssue]:
    input_path = validate_directory_path(request.input_path, must_exist=True)
    service = LibraryScanService()
    return await service.scan_library_health(input_path)


@router.get("/library-cover")
async def get_library_cover(path: str = Query(...)) -> Response:
    folder_path = validate_directory_path(path, must_exist=True)
    service = LibraryScanService()
    extracted = await service.extract_cover_bytes(folder_path)
    if not extracted:
        raise HTTPException(status_code=404, detail="Cover art not found")
    data, mime = extracted
    return Response(content=data, media_type=mime)


@router.post("/identify")
async def identify_albums(albums: list[Album]) -> list[Album]:
    service = IdentificationService()
    return await service.identify_all(albums)


@router.post("/identify/with-options")
async def identify_albums_with_options(request: IdentifyRequest) -> list[Album]:
    service = IdentificationService()
    return await service.identify_all(
        request.albums,
        min_confidence=request.options.min_confidence,
        offline_mode=request.options.offline_mode,
    )


@router.post("/identify/search")
async def search_releases(request: SearchReleaseRequest) -> list[dict[str, Any]]:
    service = IdentificationService()
    return await service.search_releases(request.artist, request.album)


@router.post("/identify/resolve")
async def resolve_release(request: ResolveReleaseRequest) -> Album:
    service = IdentificationService()
    return await service.resolve_release(request.album, request.mb_release_id)


@router.post("/tag")
async def tag_files(albums: list[Album]) -> list[Album]:
    service = TaggingService()
    return await service.tag_all(albums)


@router.post("/tag/with-options")
async def tag_files_with_options(request: TagRequest) -> list[Album]:
    service = TaggingService()
    return await service.tag_all(request.albums, options=request.options)


@router.post("/organize/preview")
async def preview_organize(request: OrganizeRequest) -> dict[str, Any]:
    service = OrganizationService(request.output_path)
    opts = request.options.model_copy(update={"dry_run": True})
    return await service.organize_all(request.albums, options=opts)


@router.post("/organize")
async def organize_files(request: OrganizeRequest) -> dict[str, Any]:
    service = OrganizationService(request.output_path)
    return await service.organize_all(request.albums, options=request.options)


@router.post("/jobs/scan")
async def start_scan_job(request: ScanRequest) -> JobStatus:
    input_path = validate_directory_path(request.input_path, must_exist=True)
    service = LibraryScanService()

    async def _run(cb: Any) -> list[dict[str, Any]]:
        albums = await service.scan_directory(input_path, progress_cb=cb)
        return [a.model_dump(mode="json") for a in albums]

    return job_manager.start_job("scan", _run)


@router.post("/jobs/identify")
async def start_identify_job(request: IdentifyRequest) -> JobStatus:
    service = IdentificationService()

    async def _run(cb: Any) -> list[dict[str, Any]]:
        albums = await service.identify_all(
            request.albums,
            min_confidence=request.options.min_confidence,
            offline_mode=request.options.offline_mode,
            progress_cb=cb,
        )
        return [a.model_dump(mode="json") for a in albums]

    return job_manager.start_job("identify", _run)


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str) -> JobStatus:
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/undo/sessions")
async def list_undo_sessions() -> list[UndoSession]:
    return UndoService().list_sessions()


@router.post("/undo/rollback/{session_id}")
async def rollback_undo_session(session_id: str) -> dict[str, Any]:
    service = UndoService()
    try:
        return await service.rollback_session(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/system/shutdown")
async def shutdown_application(x_shutdown_token: str | None = Header(default=None)) -> dict[str, str]:
    if not is_shutdown_allowed(x_shutdown_token):
        raise HTTPException(status_code=403, detail="Shutdown endpoint is disabled in this environment.")

    def kill_server() -> None:
        time.sleep(1)
        os.kill(os.getpid(), signal.SIGINT)

    threading.Thread(target=kill_server, daemon=True).start()
    return {"status": "shutting_down", "message": "Server will shutdown in 1 second"}
