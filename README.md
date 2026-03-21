# Instant Prospect Lookup

Greenfield sales-enrichment product with three parts:

- `backend/`: FastAPI API, persistence, lookup orchestration, deep research jobs, HubSpot sync.
- `web/`: Next.js team console for auth, history, settings, and lookup detail.
- `extension/`: Chrome MV3 extension for highlight-driven prospect lookup on LinkedIn and company sites.

## Local development

1. Copy `.env.example` to `.env`.
2. Backend:
   - Create a virtualenv.
   - `pip install -r backend/requirements.txt`
   - `uvicorn app.main:app --reload --app-dir backend`
3. Web:
   - `cd web`
   - `npm install`
   - `npm run dev`
4. Extension:
   - `cd extension`
   - `npm install`
   - `npm run build`
   - Load `extension/dist` as an unpacked Chrome extension.

## One-command startup on Windows

After the first-time installs are done, you can start the local stack with one command instead of three terminals:

- `start-dev.cmd`

That launcher starts:

- the FastAPI backend
- the Next.js web app
- the extension build watcher

Helpful options:

- `start-dev.cmd --check`
- `start-dev.cmd --skip-extension`

## Demo mode

If provider keys are missing, the backend falls back to synthetic/demo research so the UI remains usable end to end. Every synthetic record is tagged in the API payloads.

## Docker

`docker compose up --build`

That starts Postgres, Redis, the API, and the background worker. The web console can still run locally with `npm run dev`.

