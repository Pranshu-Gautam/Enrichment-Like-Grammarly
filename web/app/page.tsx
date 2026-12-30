"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { AuthPanel } from "../components/auth-panel";
import { getToken } from "../lib/api";

export default function HomePage() {
  const router = useRouter();

  useEffect(() => {
    if (getToken()) {
      router.replace("/lookups");
    }
  }, [router]);

  return (
    <main className="hero">
      <section className="card">
        <div className="hero">
          <div>
            <h1>Highlight a name. Get the dossier before the tab changes.</h1>
            <p>
              The extension captures the selected prospect, resolves the right person, builds a quick sales brief with
              citations, and lets the rep deepen or sync the result into HubSpot when the data is good enough.
            </p>
          </div>
          <div className="kpi-row">
            <div className="kpi">
              <span className="muted">Quick brief</span>
              <strong>1 click</strong>
            </div>
            <div className="kpi">
              <span className="muted">Deep dossier</span>
              <strong>Queued</strong>
            </div>
            <div className="kpi">
              <span className="muted">Contact tiers</span>
              <strong>Explicit</strong>
            </div>
          </div>
        </div>
      </section>
      <AuthPanel onAuthenticated={() => router.push("/lookups")} />
    </main>
  );
}
