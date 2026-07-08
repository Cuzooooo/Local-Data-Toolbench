# Local Data Toolbench

Local desktop toolbench for manufacturing and data workflows. The first built-in tool cleans inspection data exported from test equipment without sending files to a server.

## Stack

- Frontend: React, TypeScript, Vite, Ant Design, TanStack Table
- Backend: FastAPI, Polars, SQLite, SQLAlchemy, Pandas/openpyxl
- Storage: uploaded source files, Parquet working datasets, SQLite metadata

## Run Locally

Backend:

```bash
cd backend
python3 -m venv .venv312
source .venv312/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Desktop App

Build the frontend first:

```bash
cd frontend
npm run build
```

Then start the desktop shell:

```bash
python desktop.py
```

This opens a native window on macOS and Windows via `pywebview`, while the FastAPI backend runs locally in the same process.

## Update Notifications

The frontend can check a remote JSON manifest on startup and show an update dialog when a newer version is available.

1. Publish a JSON file like `update-manifest.example.json` to a stable URL.
2. Build the frontend with the current app version and manifest URL:

```bash
cd frontend
VITE_APP_VERSION=0.1.0 VITE_UPDATE_MANIFEST_URL=https://example.com/update-manifest.json npm run build
```

Manifest format:

```json
{
  "version": "0.1.1",
  "notes": ["Fix export issues.", "Improve cleaning speed."],
  "download_url": "https://example.com/downloads/local-data-toolbench-0.1.1.dmg"
}
```

When `version` is newer than `VITE_APP_VERSION`, users see a dialog with an "立即更新" button that opens `download_url`.

## Core Workflow

1. Open the local desktop app or local web UI.
2. The app creates a local inspection-cleaning task automatically.
3. Upload one or more CSV/XLSX inspection files.
4. Save field mappings from device-specific headers to standard fields.
5. Enable optional rules and preview their effect.
6. Apply the confirmed rules to a new local dataset version.
7. Export cleaned data, anomaly details, duplicate details, and an HTML report.

## Local Tool Platform Direction

- The app is designed to run locally only; FastAPI listens on `127.0.0.1` when started by the desktop shell.
- Tool entries are exposed through `/tools`.
- The inspection cleaner is the first built-in tool and creates sessions through `/tools/inspection-cleaner/sessions`.
- Existing `/projects` routes remain as the internal persistence layer for dataset versions, mappings, rule runs, and exports.
