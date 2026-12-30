# Deploying the beta

The compose stack is a local-development environment. To host it, terminate HTTPS at a trusted reverse proxy, expose only the web/API ingress, and keep Postgres and Redis on a private network. Configure request-body and login/registration rate limits at the ingress. The application bounds input sizes and daily workspace research, but it does not supply a distributed authentication rate limiter or email verification.

Required production settings:

```dotenv
ENVIRONMENT=production
RESEARCH_MODE=live
JWT_SECRET=<a random secret of at least 32 characters>
INTEGRATION_ENCRYPTION_KEY=<a Fernet key; keep this with your encrypted backups>
WEB_BASE_URL=https://research.example.com
APP_BASE_URL=https://api.research.example.com
NEXT_PUBLIC_API_BASE_URL=https://api.research.example.com
EXTENSION_ORIGINS=["chrome-extension://<your-installed-extension-id>"]
DATABASE_URL=postgresql+psycopg://<user>:<password>@<private-host>/<database>
REDIS_URL=redis://<private-host>:6379/0
QUEUE_MODE=rq
PERPLEXITY_API_KEY=<server-side research key>
MAX_LOOKUPS_PER_DAY=100
```

`NEXT_PUBLIC_API_BASE_URL` is a build-time value for the web app. Rebuild the image when changing it. Use the same environment and research mode on API and worker. Configure HubSpot credentials through workspace Settings; the global `HUBSPOT_ACCESS_TOKEN` variable is not an export destination.

Before starting a production API, take a database backup and run `python -m alembic -c backend/alembic.ini upgrade head` from the checkout root. The API refuses an out-of-date production schema. The backend image runs the equivalent migration before its API command; use a single migration job before multiple API replicas. Start workers only after migrations complete.

The baseline adopts existing legacy tables without dropping data and adds the encrypted connection table when needed. Validate adoption on a backup before using it on a live database. Baseline downgrade is disabled deliberately; restore a tested backup to roll back. Future changes require forward revisions.

Verify `/v1/health`, registration/login, site rules, a quick demo lookup, a Redis-backed deep job, and browser polling. Test a live provider call and a CRM handoff in a dedicated HubSpot portal before enabling real team data. Code/tests do not establish live research accuracy or an operator's compliance obligations.

Back up Postgres regularly with `pg_dump` into encrypted storage and preserve `INTEGRATION_ENCRYPTION_KEY` separately with controlled access. Restore to a new isolated database with `pg_restore`, run migrations, and validate lookup and integration reads before switching traffic. Losing the encryption key requires reconnecting tokens. Do not restore production data into public test environments.

For retention, delete saved research from its detail page or `DELETE /v1/lookups/{id}`. This removes its local candidates, sources, contacts, findings and export history; it does not delete HubSpot records or provider-held data. Choose a retention schedule appropriate for the deployment. There is no automatic destructive retention job.

Provider logs contain stage, attempt count and timing, not prompt bodies or credentials. Job failures use public error messages. Monitor queue depth, expired jobs, provider latency/failures, daily allowance responses and partial CRM exports. An uncertain CRM write is not replayed automatically: inspect the saved contact ID and HubSpot before repairing or starting a new operation.
