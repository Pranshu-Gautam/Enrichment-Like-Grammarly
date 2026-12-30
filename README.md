# Instant Prospect Lookup

[![Tests and builds](https://github.com/Pranshu-Gautam/Enrichment-Like-Grammarly/actions/workflows/ci.yml/badge.svg)](https://github.com/Pranshu-Gautam/Enrichment-Like-Grammarly/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-087c68.svg)](LICENSE)

An open-source sales research assistant. Highlight a person on an enabled website, open a persistent browser panel, confirm the match, inspect the evidence, and prepare a CRM handoff without losing your place.

**Status: beta.** Demo mode works without paid API keys. Live research uses Perplexity. Provider output is not independently verified; a citation excerpt matching a retrieved snippet is evidence to inspect, not proof that a claim is true. Do not treat generated email patterns or outreach hypotheses as facts.

![Demo research workspace](docs/images/workspace.png)

## What you can do

- Research from a Chrome side panel, context menu, keyboard shortcut, or manual web form.
- Opt into a small selection action on individual sites; broad persistent access is optional.
- Confirm ambiguous matches and reject the wrong person.
- Read quick briefs, source-matched findings, full dossiers, and visibly labeled hypotheses.
- Keep research running in Redis/RQ, reopen the panel, and see terminal status automatically.
- Search and page through saved research, copy briefs, and edit outreach starters.
- Preview CRM fields, use a workspace-specific encrypted HubSpot connection, and attach notes to the intended contact.
- Delete saved research and local export history. Deleting local records does not delete HubSpot data.

## Run the demo locally

Requires Python 3.12+, Node 22+, and Chrome 116+. The automated checks run on Python 3.12 and Node 22. From a checkout:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python scripts/configure.py
npm ci --prefix web
npm ci --prefix extension
.venv/bin/python scripts/dev.py
```

On Windows, use `py -3.12 -m venv .venv`, `.venv\Scripts\python.exe` in place of `.venv/bin/python`, then `start-dev.cmd`. The launcher starts the API, web console and extension watcher, and stops its child processes on exit.

Open [the console](http://127.0.0.1:3000), create a workspace, and keep `127.0.0.1` consistent across local URLs. `scripts/configure.py` creates a demo `.env` with random local secrets and preserves an existing file.

To load the extension:

1. Run `npm run build --prefix extension`.
2. Open `chrome://extensions`, enable Developer mode, and choose **Load unpacked → extension/dist**.
3. Open its toolbar action to show the side panel, sign in, and highlight a name on an enabled site.
4. Use **Refresh selection**, the selection context menu, or **Alt+Shift+P**. For the floating action, choose **Enable selection button on this site** and grant that site's permission.

Only `linkedin.com` is enabled initially. Add concrete company hostnames in workspace Settings; a rule includes that host and subdomains. Workspace policy and browser permission must both allow the site. Selections are tied to the tab and URL and expire after five minutes. Input/editable-field selections are ignored. Research is sent only after a deliberate research action.

The extension defaults to the local API. Use its **API server** setting to connect to another HTTPS deployment and approve access to that origin. Workspace owners connect HubSpot in the web console's Settings.

## Run the complete Docker stack

After creating `.env` as above:

```bash
docker compose up --build
```

This runs Postgres, Redis, the API, worker, and web console, with health checks and migrations. Only the API and web ports are exposed, bound to loopback. The database password comes from the generated `.env`. For a hosted deployment, read [deployment guidance](docs/DEPLOYMENT.md); the compose file is a local-development setup.

## Demo and live modes

| Mode | Research | CRM handoff |
| --- | --- | --- |
| `RESEARCH_MODE=demo` | Clearly labeled synthetic examples; no provider calls, even if a key exists | Preview only, even if a workspace token exists |
| `RESEARCH_MODE=live` | Requires `PERPLEXITY_API_KEY`; missing credentials return an error and empty matches stay empty | Requires that workspace's HubSpot connection |
| Saved demo record after changing to live | Remains demo | Preview only |
| Unknown saved provenance | Marked unknown | Export blocked |

The default is live; `.env.example` explicitly opts into demo. Set the same mode on API and worker and restart after changing it. Never commit `.env`.

Contact labels mean:

- **Provider-sourced:** returned by the research provider; not independently verified.
- **Inferred:** a hypothesis or pattern, excluded from exports unless both workspace policy and the request permit it.
- **Unverified:** missing or unsupported confidence. Historical `verified` labels are downgraded.
- **Demo:** synthetic data. Never eligible for live CRM writes.

Sources show retrieval/publication metadata when available. **Snippet matched** means the claim supplied an exact excerpt found in a returned source snippet. Unsupported statements and hypotheses remain visible as such. Independent identity/contact verification and exhaustive research-quality evaluation are not provided.

## Connect live services

Set `RESEARCH_MODE=live` and `PERPLEXITY_API_KEY`. The adapter uses Perplexity's Responses-compatible Agent API with schema validation, bounded retries and output budgets. Provider presets/base URL are configurable in `.env.example`.

For HubSpot, generate an encryption key through `scripts/configure.py` or `Fernet.generate_key()`, preserve it with your backups, and save the workspace private-app token in **Settings**. Use contact read/write and notes write scopes. A server-wide `HUBSPOT_ACCESS_TOKEN` is intentionally not used for live exports.

Review fields before confirming. When there is no eligible email, specify an existing HubSpot contact ID to attach a note; the app does not create unattached notes or guess a contact. Notes include a timestamp and contact association. Repeating an identical export returns the saved operation rather than creating duplicate notes. A partial/uncertain external write requires review in HubSpot; automatic replay is blocked. Rotate or disconnect credentials through Settings.

## Validate changes

```bash
.venv/bin/python -m pytest backend/tests -q
npm ci --prefix web
npm ci --prefix extension
cd web
npx playwright install --with-deps chromium
npm run test:trust
```

The browser command builds both clients, type-checks the extension, tests the console and compiled panel, and loads the packaged extension in Chromium. Tests stub research/CRM services. They do not consume paid research or write to a real CRM.

Set `REDIS_TEST_URL` to a **dedicated** Redis test database and `POSTGRES_TEST_URL` to an **empty dedicated** Postgres database to run the real queue/migration integration tests. CI supplies both. Never point those variables at production data.

```bash
npm audit --prefix web
npm audit --prefix extension
uv tool run pip-audit -r backend/requirements.txt
```

## Architecture and contribution

FastAPI/SQLModel API (`backend/`), Next.js console (`web/`), React/Vite MV3 extension (`extension/`), Postgres or SQLite, and inline or Redis/RQ jobs. Claim matching is in `services/evidence.py`; shared trust rules are in `services/trust.py`; tokens are encrypted in `services/integrations.py`. Versioned Alembic migrations live in `backend/migrations/`.

Read [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and the [research evaluation guide](docs/EVALUATION.md). Code is licensed under [MIT](LICENSE). Third-party services, datasets, and dependencies retain their own licenses and terms.
