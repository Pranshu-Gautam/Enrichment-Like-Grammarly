type Props = {
  label: string;
};

export function StatusBadge({ label }: Props) {
  const normalized = label.toLowerCase();
  const className =
    normalized.includes("failed") || normalized.includes("error")
      ? "status danger"
      : normalized.includes("queued") || normalized.includes("running")
        ? "status warning"
        : ["demo", "inferred", "unverified", "unknown", "unassessed", "provider-sourced", "missing", "no_matches"].includes(normalized) || normalized.includes("not_started")
          ? "status neutral"
          : "status";

  return <span className={className}>{normalized === "demo" ? "demo / preview" : label.replaceAll("_", " ")}</span>;
}

