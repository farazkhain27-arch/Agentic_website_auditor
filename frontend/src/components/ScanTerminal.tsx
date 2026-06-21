import { useEffect, useRef } from "react";
import type { AuditProgressEvent } from "../types/audit";

interface Props {
  events: AuditProgressEvent[];
  progressPct: number;
}

const AGENT_ICONS: Record<string, string> = {
  queued: "○",
  crawling: "◌",
  analyzing: "◑",
  scoring: "◐",
  reporting: "◓",
  completed: "●",
  failed: "✕",
};

export default function ScanTerminal({ events, progressPct }: Props) {
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [events]);

  return (
    <div style={styles.wrap}>
      <div style={styles.titleBar}>
        <span style={styles.dot} />
        <span style={styles.titleText}>websentry — agent log</span>
        <span style={styles.progressText}>{progressPct}%</span>
      </div>

      <div style={styles.progressTrack}>
        <div style={{ ...styles.progressFill, width: `${progressPct}%` }} />
      </div>

      <div ref={logRef} style={styles.log}>
        {events.length === 0 && (
          <div style={styles.lineDim}>waiting for agents to start…</div>
        )}
        {events.map((evt, i) => (
          <div key={i} style={styles.line}>
            <span style={styles.icon}>{AGENT_ICONS[evt.status] ?? "•"}</span>
            <span style={styles.lineText}>{evt.message}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  wrap: {
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "var(--radius)",
    overflow: "hidden",
    maxWidth: 760,
    margin: "24px auto 0",
  },
  titleBar: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    padding: "8px 14px",
    background: "var(--surface-raised)",
    borderBottom: "1px solid var(--border)",
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: "50%",
    background: "var(--accent)",
    boxShadow: "0 0 8px var(--accent-glow)",
  },
  titleText: {
    fontFamily: "var(--font-mono)",
    fontSize: 12,
    color: "var(--text-secondary)",
    flex: 1,
  },
  progressText: {
    fontFamily: "var(--font-mono)",
    fontSize: 12,
    color: "var(--accent)",
  },
  progressTrack: {
    height: 2,
    background: "var(--border)",
  },
  progressFill: {
    height: "100%",
    background: "var(--accent)",
    transition: "width 0.4s ease",
  },
  log: {
    fontFamily: "var(--font-mono)",
    fontSize: 12.5,
    padding: "12px 14px",
    maxHeight: 220,
    overflowY: "auto",
    lineHeight: 1.7,
  },
  line: { display: "flex", gap: 8, color: "var(--text-primary)" },
  lineDim: { color: "var(--text-dim)" },
  icon: { color: "var(--accent)", flexShrink: 0 },
  lineText: { wordBreak: "break-word" },
};
