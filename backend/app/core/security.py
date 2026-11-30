import os
import sys
from pathlib import Path

from fastapi import HTTPException

from app.core.settings import settings

FORBIDDEN_SYSTEM_PATHS = {
    Path("/"),
    Path("/bin"),
    Path("/boot"),
    Path("/dev"),
    Path("/etc"),
    Path("/lib"),
    Path("/lib64"),
    Path("/proc"),
    Path("/root"),
    Path("/sbin"),
    Path("/sys"),
    Path("/usr"),
    Path("/var"),
}


def _is_forbidden_system_path(resolved: Path) -> bool:
    if resolved in FORBIDDEN_SYSTEM_PATHS:
        return True
    if os.name == "nt":
        upper = str(resolved).upper()
        if upper in {"C:\\", "C:\\WINDOWS", "C:\\PROGRAM FILES", "C:\\PROGRAM FILES (X86)"}:
            return True
    return False


def validate_directory_path(raw_path: str, must_exist: bool = True) -> Path:
    """Validate and resolve a user-supplied directory path against security boundaries."""
    if not raw_path or not raw_path.strip() or "\x00" in raw_path:
        raise HTTPException(status_code=400, detail="Invalid directory path.")

    candidate = Path(raw_path.strip())
    try:
        resolved = candidate.resolve(strict=must_exist)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Path not found: {raw_path}") from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid path: {raw_path}") from exc

    if _is_forbidden_system_path(resolved):
        raise HTTPException(status_code=403, detail=f"Access to system path is forbidden: {resolved}")

    if settings.ALLOWED_ROOTS:
        allowed = [root.resolve() for root in settings.ALLOWED_ROOTS]
        if not any(resolved == root or resolved.is_relative_to(root) for root in allowed):
            raise HTTPException(
                status_code=403,
                detail="Path is outside configured ALLOWED_ROOTS.",
            )

    if must_exist and not resolved.is_dir():
        raise HTTPException(status_code=400, detail=f"Path is not a directory: {raw_path}")

    return resolved


def validate_file_path(raw_path: str | Path, must_exist: bool = True) -> Path:
    """Validate and resolve a file path against ALLOWED_ROOTS and system boundaries."""
    text = str(raw_path)
    if not text.strip() or "\x00" in text:
        raise HTTPException(status_code=400, detail="Invalid file path.")

    try:
        resolved = Path(text).resolve(strict=must_exist)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"File not found: {raw_path}") from exc
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid file path: {raw_path}") from exc

    if _is_forbidden_system_path(resolved.parent):
        raise HTTPException(status_code=403, detail="Access to system directory is forbidden.")

    if settings.ALLOWED_ROOTS:
        allowed = [root.resolve() for root in settings.ALLOWED_ROOTS]
        if not any(resolved == root or resolved.is_relative_to(root) for root in allowed):
            raise HTTPException(status_code=403, detail="File path is outside configured ALLOWED_ROOTS.")

    return resolved


def is_shutdown_allowed(provided_token: str | None = None) -> bool:
    """Only allow process shutdown in frozen portable mode or when explicitly enabled."""
    if settings.SHUTDOWN_TOKEN:
        return provided_token == settings.SHUTDOWN_TOKEN
    if settings.ALLOW_SHUTDOWN is not None:
        return settings.ALLOW_SHUTDOWN
    return getattr(sys, "frozen", False) or settings.APP_ENV == "development"
