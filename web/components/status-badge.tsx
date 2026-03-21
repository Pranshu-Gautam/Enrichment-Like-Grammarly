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
        : normalized.includes("not_started")
          ? "status neutral"
          : "status";

  return <span className={className}>{label.replaceAll("_", " ")}</span>;
}

