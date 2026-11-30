# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Calendar Versioning (CalVer)](https://calver.org/) (`YYYY.MM.PATCH`).

## [Unreleased]

### Added
- **Safe Mode (Default):** Non-destructive copy-only mode with collision protection and no automatic deletion of source folders.
- **Dry-Run Preview:** Inspect planned tag changes, target directories, and file collisions before executing writes or moves.
- **Match Confidence Score:** Transparent 0–100% confidence breakdown combining MusicBrainz score, track count, durations, release status, and cover availability.
- **Undo Journal & Rollback:** Local JSON snapshots of tag changes and file moves with 1-click rollback.
- **Multi-Disc & Sampler Support:** Automatic grouping of `CD1`/`CD2` subfolders, `Various Artists` detection, and smart track-to-file matching.
- **M4A Tagging & On-Demand Health Covers:** Added MP4/M4A tagging and lightweight on-demand cover loading for Library Health Check.
- **ER-DesignSystem UI:** Modularized frontend with Light/Dark/System theme switching, semantic CSS tokens, and accessible modals.

### Security
- Removed `verify=False` from MusicBrainz HTTP clients and switched CoverArtArchive URLs to `https://`.
- Added path validation (`ALLOWED_ROOTS` and system-directory protection) and restricted `/api/v1/system/shutdown`.
- Hardened root `Dockerfile` with non-root `appuser` and `HEALTHCHECK`.
