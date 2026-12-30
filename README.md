# Instant Prospect Lookup

Chrome extension plus web console for sales reps who want to highlight a person's name on LinkedIn or a company page and get a quick prospect brief, deeper dossier, and optional HubSpot sync.

This repository is a working beta, not a finished production product. The UI, API, extension, and data model are in place, but a meaningful part of the research stack is still synthetic or stubbed.

## Explicit research modes and trust labels

Set `RESEARCH_MODE=demo` or `RESEARCH_MODE=live` on the API **and worker**, then restart both. The default is `live`; `.env.example` explicitly selects `demo` for local evaluation. Existing `.env` files must choose a mode explicitly if demo behavior is desired.

| Configuration | Research | HubSpot action |
| --- | --- | --- |
| `RESEARCH_MODE=demo` | Labeled synthetic examples; no research-provider calls, even if a key exists | Demo preview only; no external writes, even if a token exists |
| `RESEARCH_MODE=live` with a research key | Perplexity output, labeled as not independently verified | Live export requires a HubSpot token and a live lookup |
| `RESEARCH_MODE=live` without a research key | Clear HTTP 503; no synthetic fallback | Existing live lookups still require a HubSpot token |
| Demo lookup opened after switching to live | Remains demo | Preview only; it cannot be exported live |
| Saved lookup with unknown provenance | Shown as unknown | Export blocked; start a new lookup |

Empty live candidate results return `no_matches`. Provider errors are errors, never demo results. Quick/deep enrichment cannot mix records from different modes; start a new lookup after switching modes. Mode metadata is stored in the existing result JSON, so this change does not require a database schema migration.

Contact labels are `provider-sourced`, `inferred`, `unverified`, or `demo`. Provider-sourced means returned by the research provider; it is not independent verification. Missing/unrecognized confidence and historical `verified` labels become unverified. Synthetic contacts always display as demo. The current pipeline has no independent contact verifier and does not issue verified labels. Source credibility is unassessed, rather than inferred from HTTPS. Live research no longer fabricates profile slugs or generates email patterns from arbitrary search-result domains.

Older synthetic records and old completed demo exports are interpreted conservatively when read, without rewriting stored history. Their display labels and summary counts are corrected, and CRM export checks use the same trust rules. Claims still need the claim-specific evidence work described in the roadmap below.

## What exists today

- `backend/`
  - FastAPI API
  - SQLModel persistence
  - auth, lookup orchestration, workspace settings, deep-job queue wiring, HubSpot sync endpoint
- `web/`
  - Next.js team console
  - auth flow, lookup history, lookup detail, settings page
- `extension/`
  - Chrome MV3 popup
  - selection capture, candidate resolution flow, quick brief, deepen action, HubSpot sync action

## Current product status

The app builds and the automated API smoke test passes, but the product is only partially real:

- Candidate resolution, quick research, and deep dossier generation now run through Perplexity when `PERPLEXITY_API_KEY` is configured.
- Explicit demo mode returns labeled synthetic data. Missing credentials in live mode cause an error.
- Contact data is still limited because the app is intentionally not using a dedicated contact database in this version.
- Workspace host restrictions exist in settings, but they are not enforced by the extension yet.
- HubSpot actions preview in demo mode and for saved demo records. Live sync requires a token and performs a limited contact upsert.

If you want a stronger production product, the next engineering step is to harden the Perplexity-backed pipeline and improve source mapping, failure handling, and contact quality.

## Architecture

### Backend

- Entry point: `backend/app/main.py`
- Routes:
  - `backend/app/api/routes/auth.py`
  - `backend/app/api/routes/lookups.py`
  - `backend/app/api/routes/settings.py`
  - `backend/app/api/routes/health.py`
- Core services:
  - `backend/app/services/providers.py`
  - `backend/app/services/lookup_engine.py`
  - `backend/app/services/hubspot.py`
  - `backend/app/services/queue.py`
  - `backend/app/services/jobs.py`
- Persistence:
  - `backend/app/models.py`
  - `backend/app/db.py`

### Web console

- App router pages:
  - `web/app/page.tsx`
  - `web/app/lookups/page.tsx`
  - `web/app/lookups/[id]/page.tsx`
  - `web/app/settings/page.tsx`
- Shared client API:
  - `web/lib/api.ts`

### Chrome extension

- Manifest:
  - `extension/public/manifest.json`
- Popup:
  - `extension/src/popup.tsx`
- Page capture:
  - `extension/public/content.js`
- Extension API client:
  - `extension/src/lib/api.ts`

## Current flow

1. Rep highlights a name on a page.
2. Extension captures:
   - selected text
   - page URL
   - page title
   - a bounded surrounding snippet
3. Extension calls `POST /v1/lookups/resolve`.
4. Backend creates a lookup and returns one candidate or several ranked candidates.
5. Extension or web console calls `POST /v1/lookups`.
6. Backend stores sources, contacts, findings, and a quick brief.
7. User can call `POST /v1/lookups/{id}/deepen`.
8. User can call `POST /v1/lookups/{id}/hubspot-sync`.

## What is real vs synthetic

### Real

- auth and workspace isolation
- lookup persistence
- candidate and lookup records
- quick/deep/hubspot status tracking
- extension capture and popup workflow
- web console history and detail views
- queue wiring for inline or Redis/RQ execution

### Synthetic or incomplete

- person resolution quality
- web research quality
- deep dossier quality
- contact enrichment quality
- source citation quality
- enforcement of supported host patterns
- full HubSpot object association workflow

## Local development

Use `127.0.0.1` consistently for local development. The repo has had `localhost` versus `127.0.0.1` mismatches before, and those can cause browser fetch and CORS issues.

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

### Prerequisites

- Python 3.12+
- Node 20+
- Chrome
- Optional: Docker Desktop
- Optional: Redis and Postgres if you want queued jobs instead of inline SQLite mode

### 1. Configure environment

```powershell
Copy-Item .env.example .env
```

Default local values use:

- API: `http://127.0.0.1:8000`
- web: `http://127.0.0.1:3000`
- database: local SQLite file `prospect_lookup.db`
- queue mode: `inline`

### 2. Start the backend

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
python -m uvicorn app.main:app --reload --app-dir backend --host 127.0.0.1 --port 8000
```

Health check:

```powershell
Invoke-WebRequest http://127.0.0.1:8000/v1/health
```

### 3. Start the web console

```powershell
cd web
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open:

- `http://127.0.0.1:3000`

### 4. Build and load the extension

```powershell
cd extension
npm install
npm run build
```

In Chrome:

1. Open `chrome://extensions`
2. Enable Developer mode
3. Click `Load unpacked`
4. Select `extension/dist`

## Docker mode

```powershell
docker compose up --build
```

This starts:

- Postgres
- Redis
- API
- background worker

The web console still runs separately from `web/`.

## Validation commands

```powershell
python -m pytest backend/tests/test_api.py
cd web; npm run build
cd ../extension; npm run build
```

Current repo status:

- API smoke test passes
- web production build passes
- extension production build passes

That means the code compiles and basic API flow works in test mode. It does not mean the research quality or live-provider behavior is production ready.

## Environment variables

### Required for local demo

- `JWT_SECRET`
- `RESEARCH_MODE=demo` (explicit opt-in)

Provider and CRM credentials can be empty in explicit demo mode.

### Optional integrations

- `PERPLEXITY_API_KEY`
- `PERPLEXITY_API_BASE`
- `PERPLEXITY_QUICK_PRESET`
- `PERPLEXITY_DEEP_PRESET`
- `HUBSPOT_ACCESS_TOKEN`

`PERPLEXITY_API_KEY` is required for live research; `HUBSPOT_ACCESS_TOKEN` is required for live CRM writes. Supplying keys does not change `RESEARCH_MODE`.

## Why it currently feels broken

The main problem is not compile failure. The main problem is that the product promise is ahead of the real enrichment pipeline.

### Specific reasons

- Demo mode deliberately returns synthetic research; live mode must be configured separately.
- Deep research is better than before, but source-to-claim mapping is still fairly shallow.
- Contact confidence tiers exist in the model, but Perplexity alone is not a full contact enrichment system.
- Structured-output failures from Perplexity still need stronger retry and fallback logic for production use.
- Workspace settings imply host controls, but the extension still captures from generic `http` and `https` pages.
- HubSpot sync is too shallow for real sales ops workflows.

## Recommended improvement roadmap

### 1. Harden the Perplexity research layer

Target files:

- `backend/app/services/providers.py`
- `backend/app/services/lookup_engine.py`

Do this first:

- improve prompts and schemas for candidate resolution
- add retries and better error classification for Perplexity failures
- improve source extraction so findings map more cleanly to returned search results
- persist richer source metadata from Perplexity responses
- make the quick brief more deterministic across repeated runs

### 2. Make the deep dossier genuinely useful

Target files:

- `backend/app/services/jobs.py`
- `backend/app/services/lookup_engine.py`

Needed changes:

- gather additional sources specifically for the selected candidate
- synthesize timeline, recent activity, priorities, pain points, and outreach angles from evidence
- attach more explicit provenance to every nontrivial claim
- preserve quick brief output while deep research is running

### 3. Enforce supported hosts in the extension

Target files:

- `extension/public/manifest.json`
- `extension/public/content.js`
- `extension/src/popup.tsx`

Needed changes:

- block unsupported pages clearly
- use workspace host settings instead of free capture on all pages
- improve selection validation so partial names and noisy text are rejected earlier

### 4. Harden HubSpot sync

Target files:

- `backend/app/services/hubspot.py`
- `backend/app/api/routes/settings.py`

Needed changes:

- support owner assignment from workspace settings
- create note and task associations properly when email is missing
- store sync errors and partial failures
- prevent inferred contacts from syncing unless explicitly allowed

### 5. Add observability and real failure reporting

Needed changes:

- structured logs for every provider call
- provider latency and error tracking
- explicit `last_error` updates in lookup records
- admin/debug view in the web console

### 6. Expand test coverage

Add tests for:

- ambiguous name resolution
- provider outages
- host restriction enforcement
- HubSpot sync branches
- extension selection edge cases
- queued deep jobs with Redis/RQ

## Troubleshooting

### Sign-in or fetch failures

Check:

- API is running at `http://127.0.0.1:8000`
- web is running at `http://127.0.0.1:3000`
- extension has been reloaded after a rebuild
- `.env` values match the local ports

### Extension shows no selection

- highlight text first
- use `Refresh selection` in the popup
- test on a normal `http` or `https` page
- confirm the selected text is actually a name, not an entire paragraph

### Data looks fake or repetitive

That is expected only in explicitly selected demo mode. Live mode does not fall back to synthetic data.

## Trust regression tests

Use Python 3.12 for the pinned backend dependencies. From the repository root:

```bash
python -m pytest backend/tests -q
cd web
npm ci
npx playwright install chromium
# Install extension dependencies once before running the browser suite:
npm --prefix ../extension ci
npm run test:trust
```

The browser command builds both clients (including extension TypeScript checks), then tests console mode notices, unverified labels, unknown-mode blocking, empty candidate results, and the compiled popup's CRM preview status. Browser tests stub API responses and Chrome storage APIs; they do not replace manually loading the packaged extension in Chrome. Backend tests use an isolated temporary database and stub external services, including successful live provider/CRM responses, so no real CRM writes or paid research requests occur in tests.

## Short verdict

This repo is a solid beta shell with a usable workflow:

- capture
- resolve
- enrich
- deepen
- sync

What it does not have yet is a fully hardened production research engine. The main gap now is reliability and evidence quality, not missing UI.
