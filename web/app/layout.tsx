import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";
import { ResearchModeBanner } from "../components/mode-notice";

export const metadata: Metadata = {
  title: "Instant Prospect Lookup",
  description: "Team console for highlighted prospect research, dossiers, and CRM sync.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="shell">
          <header className="topbar">
            <div className="brand">
              <h2>Instant Prospect Lookup</h2>
              <p>Source-backed enrichment for sales teams</p>
            </div>
            <nav className="nav">
              <Link href="/">Home</Link>
              <Link href="/lookups">Lookups</Link>
              <Link href="/settings">Settings</Link>
            </nav>
          </header>
          <ResearchModeBanner />
          {children}
        </div>
      </body>
    </html>
  );
}
