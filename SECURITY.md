# Security policy

Use the latest main branch or current beta release. Earlier snapshots contain known dependency and trust-label issues. This project remains a beta and has not received an independent security audit.

Report vulnerabilities privately through GitHub's **Security → Report a vulnerability** option when available. If private reporting is unavailable, contact the repository owner through their GitHub profile to arrange a private channel; do not put exploit details, prospect data, keys, or tokens in public issues. Response times are not guaranteed.

Production requires a strong JWT secret, an integration encryption key, HTTPS, explicit origins, and an up-to-date migrated database. HubSpot tokens are encrypted at rest and scoped by workspace; the first user in a workspace is its owner. New passwords use Argon2; legacy bcrypt hashes remain verifiable. Authentication tokens currently live in browser/extension storage, so a compromised client or same-origin script remains a meaningful risk. Restrict third-party scripts and protect the browser profile.

No provider or CRM key is required for demo mode. Live research sends the selected name, page URL/title and bounded surrounding context to Perplexity. CRM writes require deliberate confirmation. Use only pages and prospect data you are authorized to process. Retention and deletion controls cover this application's stored records, not external provider or CRM retention.

Review dependency updates through CI; `npm audit` and `pip-audit` are reproducible checks, not guarantees against unknown issues. Keep `.env`, backups, encryption keys and databases outside source control. Rotate exposed credentials immediately and reconnect workspace integrations after a key rotation.
