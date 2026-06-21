interface Props {
  score: number;
  grade: string;
}

const GRADE_COLORS: Record<string, string> = {
  A: "var(--low)",
  B: "var(--low)",
  C: "var(--medium)",
  D: "var(--high)",
  F: "var(--critical)",
};

export default function ScoreGauge({ score, grade }: Props) {
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;
  const color = GRADE_COLORS[grade] ?? "var(--text-secondary)";

  return (
    <div style={styles.wrap}>
      <svg width="170" height="170" viewBox="0 0 170 170">
        <circle
          cx="85" cy="85" r={radius}
          fill="none" stroke="var(--border)" strokeWidth="10"
        />
        <circle
          cx="85" cy="85" r={radius}
          fill="none" stroke={color} strokeWidth="10"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform="rotate(-90 85 85)"
          style={{ transition: "stroke-dashoffset 0.8s ease" }}
        />
        <text
          x="85" y="78" textAnchor="middle"
          fontFamily="var(--font-mono)" fontSize="34" fontWeight="700"
          fill="var(--text-primary)"
        >
          {score}
        </text>
        <text
          x="85" y="102" textAnchor="middle"
          fontFamily="var(--font-mono)" fontSize="13"
          fill="var(--text-dim)"
        >
          / 100
        </text>
      </svg>
      <div style={{ ...styles.gradeLabel, color }}>{grade}</div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  wrap: { display: "flex", flexDirection: "column", alignItems: "center", gap: 4 },
  gradeLabel: {
    fontFamily: "var(--font-mono)",
    fontSize: 24,
    fontWeight: 700,
  },
};
