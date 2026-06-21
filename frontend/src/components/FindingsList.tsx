import type { CategoryScore, Severity } from "../types/audit";

interface Props {
  categoryScores: CategoryScore[];
  filterCategory: string | null;
}

const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

const SEVERITY_COLORS: Record<Severity, string> = {
  critical: "var(--critical)",
  high: "var(--high)",
  medium: "var(--medium)",
  low: "var(--low)",
  info: "var(--info)",
};

export default function FindingsList({ categoryScores, filterCategory }: Props) {
  const relevant = filterCategory
    ? categoryScores.filter((cs) => cs.category === filterCategory)
    : categoryScores;

  const allFindings = relevant
    .flatMap((cs) => cs.top_findings)
    .sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity));

  if (allFindings.length === 0) {
    return (
      <div style={styles.empty}>
        no findings in this category — looking clean.
      </div>
    );
  }

  return (
    <div style={styles.list}>
      {allFindings.map((f, i) => (
        <div key={`${f.check_id}-${i}`} style={styles.card}>
          <div style={styles.header}>
            <span
              style={{
                ...styles.badge,
                background: SEVERITY_COLORS[f.severity],
              }}
            >
              {f.severity}
            </span>
            <span style={styles.title}>{f.title}</span>
            <span style={styles.category}>{f.category}</span>
          </div>
          <p style={styles.description}>{f.description}</p>
          <div style={styles.recBox}>
            <span style={styles.recLabel}>fix:</span> {f.recommendation}
          </div>
          {f.page_url && <div style={styles.pageUrl}>{f.page_url}</div>}
        </div>
      ))}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  list: { display: "flex", flexDirection: "column", gap: 10 },
  empty: {
    textAlign: "center",
    color: "var(--text-dim)",
    fontFamily: "var(--font-mono)",
    fontSize: 13,
    padding: "32px 0",
  },
  card: {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "var(--radius)",
    padding: "14px 16px",
  },
  header: { display: "flex", alignItems: "center", gap: 10, marginBottom: 6, flexWrap: "wrap" },
  badge: {
    fontFamily: "var(--font-mono)",
    fontSize: 10,
    fontWeight: 700,
    textTransform: "uppercase",
    color: "#031018",
    padding: "2px 8px",
    borderRadius: 4,
    letterSpacing: "0.04em",
  },
  title: { fontWeight: 600, fontSize: 14, flex: 1 },
  category: {
    fontFamily: "var(--font-mono)",
    fontSize: 10.5,
    color: "var(--text-dim)",
    textTransform: "uppercase",
  },
  description: { fontSize: 13, color: "var(--text-secondary)", margin: "0 0 8px" },
  recBox: {
    fontSize: 12.5,
    background: "var(--surface-raised)",
    borderRadius: 4,
    padding: "8px 10px",
    color: "var(--text-primary)",
  },
  recLabel: { color: "var(--accent)", fontFamily: "var(--font-mono)", fontWeight: 600 },
  pageUrl: {
    fontFamily: "var(--font-mono)",
    fontSize: 10.5,
    color: "var(--text-dim)",
    marginTop: 8,
    wordBreak: "break-all",
  },
};
