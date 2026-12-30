# Contributing

Start with the demo setup in README. Keep changes small, describe the user-visible trigger and outcome, and add tests for behavior that could regress. Run the backend suite and `npm run test:trust` from `web/` before opening a PR. CI runs both plus real Redis and Postgres checks.

Never add real prospect records, CRM tokens, API keys, `.env`, or database files to a patch or test fixture. Use fictional names and reserved test domains. Provider and CRM calls must be stubbed in normal tests; optional integration databases must be dedicated to tests.

Trust rules are part of the product contract: no synthetic fallback in live mode, no synthetic live exports, no guessed verified contacts, no generic citation lists masquerading as claim evidence. A snippet match does not imply factual verification. Preserve readable unsupported/hypothesis states when extending research.

For schema changes, add a new Alembic revision. Do not edit the frozen baseline or rely on `create_all` for production upgrades. Test a new database and a populated previous schema. Use the same research mode on the API and worker, and test queued failures and stale writes for changes to orchestration.

For extension changes, keep persistent host access optional, enforce workspace rules, preserve tab/URL binding, and test packaged Chromium startup as well as compiled React UI. New UI must be keyboard accessible and handle empty, ambiguous, loading, blocked, failed, and stale states.

By contributing, you agree that your code contributions are available under the repository's MIT license. Keep third-party notices when required. Report security issues through SECURITY.md instead of a public issue containing credentials or personal data.
