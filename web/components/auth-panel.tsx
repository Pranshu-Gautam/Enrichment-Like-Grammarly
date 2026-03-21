"use client";

import { FormEvent, useState } from "react";
import { login, register, setToken } from "../lib/api";

type AuthPanelProps = {
  onAuthenticated: () => void;
};

export function AuthPanel({ onAuthenticated }: AuthPanelProps) {
  const [mode, setMode] = useState<"register" | "login">("register");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    setError("");
    setLoading(true);
    try {
      if (mode === "register") {
        const response = await register({
          workspace_name: String(formData.get("workspace_name") || ""),
          full_name: String(formData.get("full_name") || ""),
          email: String(formData.get("email") || ""),
          password: String(formData.get("password") || ""),
        });
        setToken(response.access_token);
      } else {
        const response = await login({
          email: String(formData.get("email") || ""),
          password: String(formData.get("password") || ""),
        });
        setToken(response.access_token);
      }
      onAuthenticated();
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card stack">
      <div>
        <h3>{mode === "register" ? "Create workspace" : "Sign in"}</h3>
        <p className="muted">Use this console to inspect saved lookups, workspace settings, and CRM sync state.</p>
      </div>
      <form className="form" onSubmit={handleSubmit}>
        {mode === "register" && (
          <>
            <input name="workspace_name" placeholder="Workspace name" required />
            <input name="full_name" placeholder="Full name" required />
          </>
        )}
        <input name="email" placeholder="Work email" type="email" required />
        <input name="password" placeholder="Password" type="password" minLength={8} required />
        {error ? <div className="status danger">{error}</div> : null}
        <div className="actions">
          <button className="btn" type="submit" disabled={loading}>
            {loading ? "Working..." : mode === "register" ? "Create account" : "Sign in"}
          </button>
          <button
            className="btn secondary"
            type="button"
            onClick={() => setMode(mode === "register" ? "login" : "register")}
          >
            {mode === "register" ? "Have an account?" : "Need a workspace?"}
          </button>
        </div>
      </form>
    </div>
  );
}
