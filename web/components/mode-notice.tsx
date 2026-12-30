"use client";

import { useEffect, useState } from "react";
import { getIntegrationStatus, IntegrationStatus } from "../lib/api";

export function ModeNotice({ mode }: { mode?: string }) {
  return (
    <p className="mode-notice" role="note">
      {mode === "demo"
        ? "Demo data — synthetic examples, not verified prospect research. HubSpot actions are previews only."
        : mode === "live"
          ? "Live research — provider output has not been independently verified. Sources are research leads."
          : "Research mode unknown — treat saved results as unverified. Run a new lookup before syncing."}
    </p>
  );
}

export function ResearchModeBanner() {
  const [status, setStatus] = useState<IntegrationStatus | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    void getIntegrationStatus().then(setStatus).catch(() => setError("Research mode unavailable. Check the API connection."));
  }, []);
  if (error) return <p className="mode-notice" role="status">{error}</p>;
  if (!status) return <p className="mode-notice" role="status">Checking research mode…</p>;
  if (!status.research_ready) return <p className="mode-notice" role="status">Live research unavailable — the research provider is not configured.</p>;
  return <ModeNotice mode={status.research_mode} />;
}
