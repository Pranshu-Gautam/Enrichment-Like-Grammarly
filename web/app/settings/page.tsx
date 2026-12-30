"use client";

import { FormEvent, useEffect, useState } from "react";
import { connectHubSpot, disconnectHubSpot, getIntegrationStatus, getWorkspaceSettings, IntegrationStatus, updateWorkspaceSettings, WorkspaceSettings } from "../../lib/api";
import { StatusBadge } from "../../components/status-badge";

const DEFAULT_SETTINGS: WorkspaceSettings = {
  hubspot_default_owner: "",
  sync_inferred_contacts: false,
  allowed_host_patterns: ["linkedin.com"],
};

export default function SettingsPage() {
  const [settings, setSettings] = useState<WorkspaceSettings>(DEFAULT_SETTINGS);
  const [integrations, setIntegrations] = useState<IntegrationStatus | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [crmToken, setCrmToken] = useState("");

  useEffect(() => {
    void (async () => {
      try {
        const [workspaceSettings, statuses] = await Promise.all([getWorkspaceSettings(), getIntegrationStatus()]);
        setSettings(workspaceSettings);
        setIntegrations(statuses);
      } catch (loadError) {
        setError(loadError instanceof Error ? loadError.message : "Failed to load settings");
      }
    })();
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const updated = await updateWorkspaceSettings(settings);
      setSettings(updated);
      setMessage("Workspace settings saved.");
      setError("");
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Failed to save settings");
    }
  }

  return (
    <main className="grid two">
      <section className="card stack">
        <div>
          <h3>Workspace rules</h3>
          <p className="muted">These settings control what the extension may sync and where it should run.</p>
        </div>
        <form className="form" onSubmit={handleSubmit}>
          <input
            value={settings.hubspot_default_owner}
            onChange={(event) => setSettings({ ...settings, hubspot_default_owner: event.target.value })}
            placeholder="HubSpot owner id"
          />
          <textarea
            aria-label="Allowed site hostnames"
            value={settings.allowed_host_patterns.join("\n")}
            onChange={(event) =>
              setSettings({
                ...settings,
                allowed_host_patterns: event.target.value
                  .split("\n")
                  .map((item) => item.trim())
                  .filter(Boolean),
              })
            }
          />
          <p className="muted">One hostname per line, such as linkedin.com or example.com. Each rule includes that host and its subdomains. The extension asks for site access separately.</p>
          <label className="pill">
            <input
              checked={settings.sync_inferred_contacts}
              onChange={(event) => setSettings({ ...settings, sync_inferred_contacts: event.target.checked })}
              type="checkbox"
            />
            Allow inferred contacts in sync actions
          </label>
          <div className="actions">
            <button className="btn" type="submit">
              Save settings
            </button>
          </div>
          {message ? <div className="status">{message}</div> : null}
          {error ? <div className="status danger">{error}</div> : null}
        </form>
      </section>

      <section className="card stack">
        <div>
          <h3>Integration readiness</h3>
          <p className="muted">Demo mode must be explicitly enabled on the server. Live research and CRM sync require their respective credentials.</p>
        </div>
        <form className="form" onSubmit={async event => { event.preventDefault(); try { await connectHubSpot(crmToken); setCrmToken(""); setIntegrations(await getIntegrationStatus()); setMessage("Workspace HubSpot connection saved."); setError(""); } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed."); } }}>
          <label>HubSpot private app token<input type="password" autoComplete="off" value={crmToken} onChange={event => setCrmToken(event.target.value)} minLength={8} required /></label>
          <p className="muted">Workspace owners can connect a private app with contact read/write and notes write access. The server encrypts the token and never returns it to clients. Demo mode still makes no CRM writes.</p>
          <button className="btn" type="submit">Save workspace connection</button>
          {integrations?.hubspot ? <button className="btn secondary" type="button" onClick={async () => { try { await disconnectHubSpot(); setIntegrations(await getIntegrationStatus()); } catch (failure) { setError(failure instanceof Error ? failure.message : "Disconnect failed."); } }}>Disconnect HubSpot</button> : null}
        </form>
        {integrations ? (
          <div className="list">
            {Object.entries(integrations).map(([key, value]) => (
              <div className="list-item" key={key}>
                <h4>{key}</h4>
                <div className="meta">
                  {typeof value === "boolean" ? (
                    <StatusBadge label={value ? "configured" : "missing"} />
                  ) : (
                    <span className="pill">{value}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted">Loading integration status...</p>
        )}
      </section>
    </main>
  );
}
