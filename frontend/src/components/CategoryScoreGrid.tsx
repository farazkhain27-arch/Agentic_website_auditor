import type { CategoryScore } from "../types/audit";

interface Props {
  scores: CategoryScore[];
  activeCategory: string | null;
  onSelect: (category: string | null) => void;
}

const GRADE_COLORS: Record<string, string> = {
  A: "var(--low)", B: "var(--low)", C: "var(--medium)",
  D: "var(--high)", F: "var(--critical)",
};

const CATEGORY_LABELS: Record<string, string> = {
  performance: "Performance",
  security: "Security",
  seo: "SEO",
  accessibility: "Accessibility",
  links: "Link Health",
};

export default function CategoryScoreGrid({ scores, activeCategory, onSelect }: Props) {
  return (
    <div style={styles.grid}>
      {scores.map((cs) => {
        const isActive = activeCategory === cs.category;
        const color = GRADE_COLORS[cs.grade] ?? "var(--text-secondary)";
        const criticalCount = cs.findings_count.critical ?? 0;
        const highCount = cs.findings_count.high ?? 0;

        return (
          <button
            key={cs.category}
            onClick={() => onSelect(isActive ? null : cs.category)}
            style={{
              ...styles.card,
              ...(isActive ? styles.cardActive : {}),
            }}
          >
            <div style={styles.cardHeader}>
              <span style={styles.label}>{CATEGORY_LABELS[cs.category] ?? cs.category}</span>
              <span style={{ ...styles.grade, color }}>{cs.grade}</span>
            </div>
            <div style={styles.scoreRow}>
              <span style={{ ...styles.scoreNum, color }}>{cs.score}</span>
              <span style={styles.scoreMax}>/100</span>
            </div>
            <div style={styles.barTrack}>
              <div style={{ ...styles.barFill, width: `${cs.score}%`, background: color }} />
            </div>
            {(criticalCount > 0 || highCount > 0) && (
              <div style={styles.flagRow}>
                {criticalCount > 0 && (
                  <span style={{ ...styles.flag, color: "var(--critical)" }}>
                    {criticalCount} critical
                  </span>
                )}
                {highCount > 0 && (
                  <span style={{ ...styles.flag, color: "var(--high)" }}>
                    {highCount} high
                  </span>
                )}
              </div>
            )}
          </button>
        );
      })}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  grid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
    gap: 12,
    width: "100%",
  },
  card: {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "var(--radius)",
    padding: "14px 16px",
    textAlign: "left",
    display: "flex",
    flexDirection: "column",
    gap: 8,
    transition: "border-color 0.15s, transform 0.15s",
  },
  cardActive: {
    border: "1px solid var(--accent)",
    transform: "translateY(-2px)",
  },
  cardHeader: { display: "flex", justifyContent: "space-between", alignItems: "center" },
  label: {
    fontSize: 12,
    color: "var(--text-secondary)",
    fontFamily: "var(--font-sans)",
    fontWeight: 600,
  },
  grade: { fontFamily: "var(--font-mono)", fontWeight: 700, fontSize: 14 },
  scoreRow: { display: "flex", alignItems: "baseline", gap: 4 },
  scoreNum: { fontFamily: "var(--font-mono)", fontSize: 28, fontWeight: 700 },
  scoreMax: { fontFamily: "var(--font-mono)", fontSize: 12, color: "var(--text-dim)" },
  barTrack: { height: 4, background: "var(--border)", borderRadius: 2, overflow: "hidden" },
  barFill: { height: "100%", transition: "width 0.6s ease" },
  flagRow: { display: "flex", gap: 8 },
  flag: { fontSize: 10.5, fontFamily: "var(--font-mono)" },
};
