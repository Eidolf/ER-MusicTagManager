# ER-MusicTagManager

![CI Status](https://github.com/Eidolf/ER-MusicTagManager/actions/workflows/ci-orchestrator.yml/badge.svg?branch=nightly)
![Release](https://img.shields.io/github/v/tag/Eidolf/ER-MusicTagManager?include_prereleases&style=flat-square&label=Release)
![License](https://img.shields.io/github/license/Eidolf/ER-MusicTagManager?style=flat-square)

![Project Logo](./images/logo.png)

A production-ready, domain-driven automated music organization tool. Scans directories, identifies albums, retrieves metadata from MusicBrainz, and organizes your music library with precision.

## Project ecosystem

- [Agent instructions](AGENTS.md)
- [Project profile](https://github.com/Eidolf/ER-KnowledgeBase/blob/main/Projects/ER-MusicTagManager/README.md) (private)
- [Knowledge-Platform](https://github.com/Eidolf/Knowledge-Platform)

## 🚀 Features

### Core Functionality
- **📂 Smart Scanning**: Recursively scans directories for audio files (MP3, FLAC, OGG, WAV, M4A). Detects existing metadata and local cover art automatically.
- **🧠 Intelligent Identification**: Uses MusicBrainz to identify albums and tracks. Supports both **Automatic Matching** and **Manual Search** for difficult releases.
- **🏷️ Robust Tagging**: Writes standardized **ID3v2.3** tags for MP3, Vorbis comments for FLAC/OGG, and MP4 tags for M4A (WAV is scanned and preserved without modifying tags).
- **🛡️ Safe Mode & Dry-Run**: Non-destructive Safe Mode is enabled by default (copies instead of moving, skips collisions, never deletes source folders), with a full Dry-Run preview and Undo Journal rollback.
- **🔄 Review-First Workflow**: Scan & Identify pauses for review with a transparent Confidence Score (0–100%) before any tags or files are written.
- **💾 Round-Trip Persistence**: Once a file is tagged with a MusicBrainz ID, re-scanning MP3/FLAC/OGG/M4A files restores the release ID automatically.
- **📦 Structured Organization**: Organizes files into `Output/Artist/Artist - Album (Year)/<filename>` while preserving extra files (`.cue`, `.log`, `.m3u`, cover art).

### Technical Highlights
- **Modern UI**: Built with React + Vite + Tailwind following `ER-DesignSystem` (Light/Dark/System modes, accessible dialogs, diff-views).
- **Robust Backend**: Python FastAPI with modular services, `1 req/s` MusicBrainz rate limiting, local response caching, and background job support.
- **Cross-Platform**: Runs on Windows (Native .exe), Linux, and Docker.

## 📖 How to Use

### Portable Version (Windows/Linux)
1.  Download the latest release from the [Releases Page](https://github.com/Eidolf/ER-MusicTagManager/releases).
2.  Run the executable (`ER-MusicTagManager.exe` or `./ER-MusicTagManager`).
3.  Open your browser at `http://127.0.0.1:13010`.

### Docker Version
```bash
git clone https://github.com/Eidolf/ER-MusicTagManager.git
cd ER-MusicTagManager
docker compose up --build
```
Access the dashboard at `http://localhost:13011` (or `http://localhost:13010` for backend API).

### Workflow Guide

1.  **Configure**: Enter your **Source Directory** and **Target Directory**, and verify **Safe Mode** (enabled by default).
2.  **🔍 Scan & Identify**: Scans files and matches against MusicBrainz with a Confidence Score, then pauses for review.
3.  **Review & Fix** (If needed):
    - If albums need review, click **Review & Fix** and use **Deep Search** to select the exact release.
4.  **👁️ Preview & Write**:
    - Click **Preview (Dry-Run)** to inspect planned file and tag changes.
    - Click **Write & Organize** to embed tags and copy/move files into the target directory.
    - Use **Undo Journal** at any time to roll back a tag or organize session.

## 🛠️ Development

### Pre-Flight Checks
Before committing code, run the local validator to ensure your changes will pass CI:
```bash
./scripts/check-prepush.sh
```
This script runs local linters (Ruff, ESLint) and mimics GitHub Actions locally using `act`.

## 🏗️ Architecture

The project follows a modular, scalable structure:

- `backend/`: Python FastAPI application (DDD principles).
- `frontend/`: React + Vite application (UI/UX).
- `.github/`: CI/CD orchestrators for automated testing, linting, and releases.

## 📜 License

Distributed under the **GNU standard Affero General Public License v3.0 (AGPL-3.0)**. See `LICENSE` for more information.

