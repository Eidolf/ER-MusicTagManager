import hashlib
import json
import time
from pathlib import Path
from typing import Any

from app.core.logging import get_logger
from app.core.settings import settings

logger = get_logger(__name__)

DEFAULT_TTL_SECONDS = 7 * 24 * 3600


class LocalJsonCache:
    """Lightweight file-based JSON cache for MusicBrainz API responses."""

    def __init__(self, cache_dir: Path | None = None, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self.cache_dir = cache_dir or settings.CACHE_DIR
        self.ttl_seconds = ttl_seconds

    def _key_path(self, namespace: str, key: str) -> Path:
        digest = hashlib.sha256(f"{namespace}:{key}".encode()).hexdigest()
        return self.cache_dir / namespace / f"{digest}.json"

    def get(self, namespace: str, key: str) -> Any | None:
        path = self._key_path(namespace, key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - payload.get("ts", 0) > self.ttl_seconds:
                return None
            return payload.get("data")
        except Exception as exc:
            logger.warning("Cache read failed", path=str(path), error=str(exc))
            return None

    def set(self, namespace: str, key: str, data: Any) -> None:
        path = self._key_path(namespace, key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"ts": time.time(), "data": data}
            path.write_text(json.dumps(payload), encoding="utf-8")
        except Exception as exc:
            logger.warning("Cache write failed", path=str(path), error=str(exc))
