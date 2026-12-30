# Evaluating research quality

Automated tests verify contracts, trust labels, snippet matching, authorization, retries and orchestration. They do not measure identity accuracy or the factual correctness of live model output. Do not infer a production accuracy rate from synthetic fixtures or a passing build.

Before a team pilot, assemble about 30 authorized public professional-profile examples with a manually checked name, employer, role and original source URLs. Include common names, changed employers, no matches, missing contact data, conflicting dates and sparse company pages. Avoid republishing personal/contact data as open-source fixtures.

For each example record: the selected candidate, whether the system abstained or requested confirmation, wrong-person matches, unsupported claims, source/excerpt relevance, freshness, latency, request count and provider cost. Evaluate auto-selection precision together with coverage. For source-matched claims, separately judge whether the quote actually supports the statement; exact text matching alone is insufficient.

Run quick and deep research on the same examples and compare what new evidence was found. Ask reviewers to flag inferred priorities and pain points presented too strongly. Check that copied text and CRM notes preserve the appropriate uncertainty. Use a test CRM portal and exclude inferred contact routes unless explicit workspace policy allows them.

Set numerical release thresholds after establishing this baseline and the pilot's needs. Block release on synthetic data labeled live, a wrong-workspace read/write, an inferred value labeled verified, a stale job replacing new research, or a duplicate automatic CRM note. Keep failures as sanitized regression fixtures. Measure time to a usable brief, identity corrections and repeat use with a small pilot before expanding integrations.
