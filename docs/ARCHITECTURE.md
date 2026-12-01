# Architecture Documentation

## Overview
ER-MusicTagManager is a modular FastAPI + React/TypeScript application designed around clear service boundaries, safe file operations, and MusicBrainz integration.

## Layers

### 1. Domain Layer (`backend/app/domain`)
Contains the core Pydantic models: `Album`, `MusicFile`, `MatchBreakdown`, `OperationOptions`, `DryRunAlbumPlan`, `UndoSession`, `LibraryHealthIssue`, and `JobStatus`.

### 2. Core & Security (`backend/app/core`)
- **`settings.py`**: Environment-driven configuration (`ALLOWED_ROOTS`, `SAFE_MODE_DEFAULT`, `CACHE_DIR`, `UNDO_JOURNAL_DIR`).
- **`security.py`**: Directory/file path validation (`ALLOWED_ROOTS` & system path protection) and shutdown authorization.
- **`logging.py`**: `structlog` JSON/console logging.

### 3. Services Layer (`backend/app/services`)
- **`LibraryScanService` (`library_scan.py`)**: Async-offloaded recursive scanning, multi-disc grouping (`CD1`/`CD2`), sampler detection, MBID extraction across MP3/FLAC/OGG/M4A, and on-demand cover extraction.
- **`IdentificationService` (`identification.py`)**: TLS-verified MusicBrainz client with global `1 req/s` rate limiting, Lucene query escaping, exponential backoff retries, local JSON cache (`cache.py`), and transparent 0–100% confidence scoring.
- **`TaggingService` (`tagging.py`)**: Smart track-to-file matching (disc/track, title similarity, duration), strict ID3v2.3 writing (including `APIC` covers), FLAC/OGG Vorbis, and M4A (`MP4`) tagging.
- **`OrganizationService` (`organization.py`)**: Safe Mode (copy-only, non-destructive default), collision protection, Dry-Run planning, extra-file preservation, and empty-folder-only cleanup.
- **`UndoService` (`undo.py`)**: Local JSON undo journals for tag snapshots and file moves/copies.
- **`JobManager` (`jobs.py`)**: In-process background job tracking for large library runs.

### 4. Application/API Layer (`backend/app/api/endpoints.py`)
Thin FastAPI router exposing `/api/v1/*` endpoints for scanning, identification, dry-run preview, tagging, organizing, background jobs, undo rollback, and health checks.

### 5. Frontend Layer (`frontend/src`)
Modular React + TypeScript + Tailwind UI following `ER-DesignSystem` (Light/Dark/System theme switching, semantic CSS tokens, WCAG 2.2 AA dialogs and keyboard navigation).
