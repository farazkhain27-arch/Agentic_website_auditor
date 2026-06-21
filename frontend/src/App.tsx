import { useState, useRef, useCallback } from "react";
import ScanCommandBar from "./components/ScanCommandBar";
import ScanTerminal from "./components/ScanTerminal";
import ScoreGauge from "./components/ScoreGauge";
import CategoryScoreGrid from "./components/CategoryScoreGrid";
import FindingsList from "./components/FindingsList";
import { startAudit, streamAuditProgress, getAudit, getPdfDownloadUrl } from "./services/api";
import type { AuditReport, AuditProgressEvent, Category } from "./types/audit";

type ViewState = "idle" | "scanning" | "completed" | "failed";

export default function App() {
  const [view, setView] = useState<ViewState>("idle");
  const [report, setReport] = useState<AuditReport | null>(null);
  const [events, setEvents] = useState<AuditProgressEvent[]>([]);
  const [progressPct, setProgressPct] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const closeStreamRef = useRef<(() => void) | null>(null);

  const handleSubmit = useCallback(
    async (url: string, maxPages: number, categories: Category[]) => {
      setView("scanning");
      setEvents([]);
      setProgressPct(5);
      setErrorMsg(null);
      setReport(null);
      setActiveCategory(null);

      try {
        const initial = await startAudit({
          url, max_pages: maxPages, categories, respect_robots_txt: true,
        });

        closeStreamRef.current = streamAuditProgress(
          initial.audit_id,
          async (evt) => {
            setEvents((prev) => [...prev, evt]);
            setProgressPct(evt.progress_pct);

            if (evt.status === "completed") {
              const finalReport = await getAudit(initial.audit_id);
              setReport(finalReport);
              setView("completed");
            } else if (evt.status === "failed") {
              setErrorMsg(evt.message);
              setView("failed");
            }
          },
          () => {
            setErrorMsg("connection to scan stream lost");
            setView("failed");
          }
        );
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "failed to start audit");
        setView("failed");
      }
    },
    []
  );

  function handleReset() {
    closeStreamRef.current?.();
    setView("idle");
    setReport(null);
    setEvents([]);
    setProgressPct(0);
    setErrorMsg(null);
    setActiveCategory(null);
  }

  return (
    <div style={styles.page}>
      <header style={styles.header}>
        <div style={styles.brandRow}>
          <span style={styles.brandMark}>◆</span>
          <span style={styles.brandName}>WebSentry</span>
        </div>
        <p style={styles.tagline}>
          an agentic auditor that crawls, scores, and explains what's wrong with a website —
          performance, security, SEO, and link health, in one scan.
        </p>
      </header>

      <main style={styles.main}>
        <ScanCommandBar onSubmit={handleSubmit} disabled={view === "scanning"} />

        {(view === "scanning" || events.length > 0) && view !== "idle" && (
          <ScanTerminal events={events} progressPct={progressPct} />
        )}

        {view === "failed" && (
          <div style={styles.errorBox}>
            <span style={styles.errorTitle}>scan failed</span>
            <p style={styles.errorText}>{errorMsg}</p>
            <button onClick={handleReset} style={styles.retryButton}>try another url</button>
          </div>
        )}

        {view === "completed" && report && (
          <div style={styles.results}>
            <div style={styles.resultsHeader}>
              <div>
                <div style={styles.resultUrl}>{report.url}</div>
                <div style={styles.resultMeta}>
                  {report.pages_crawled} page{report.pages_crawled !== 1 ? "s" : ""} crawled
                </div>
              </div>
              <div style={styles.actions}>
                <a
                  href={getPdfDownloadUrl(report.audit_id)}
                  style={styles.pdfButton}
                  target="_blank" rel="noreferrer"
                >
                  ↓ export pdf
                </a>
                <button onClick={handleReset} style={styles.newScanButton}>new scan</button>
              </div>
            </div>

            <div style={styles.overviewRow}>
              <ScoreGauge score={report.overall_score ?? 0} grade={report.overall_grade ?? "F"} />
              <div style={styles.summaryBox}>
                <div style={styles.summaryLabel}>executive summary</div>
                <p style={styles.summaryText}>{report.executive_summary}</p>
              </div>
            </div>

            <CategoryScoreGrid
              scores={report.category_scores}
              activeCategory={activeCategory}
              onSelect={setActiveCategory}
            />

            <div style={styles.findingsHeader}>
              <span style={styles.findingsTitle}>
                findings {activeCategory ? `— ${activeCategory}` : ""}
              </span>
              {activeCategory && (
                <button onClick={() => setActiveCategory(null)} style={styles.clearFilter}>
                  clear filter
                </button>
              )}
            </div>
            <FindingsList categoryScores={report.category_scores} filterCategory={activeCategory} />
          </div>
        )}
      </main>

      <footer style={styles.footer}>
        severity and scores are computed by a deterministic rules engine, not an LLM —
        narrative summaries are generated by Claude.
      </footer>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: "100vh",
    display: "flex",
    flexDirection: "column",
    position: "relative",
    zIndex: 1,
  },
  header: { textAlign: "center", padding: "64px 24px 32px" },
  brandRow: { display: "flex", alignItems: "center", justifyContent: "center", gap: 10 },
  brandMark: { color: "var(--accent)", fontSize: 22 },
  brandName: {
    fontFamily: "var(--font-mono)",
    fontSize: 26,
    fontWeight: 700,
    letterSpacing: "-0.02em",
  },
  tagline: {
    color: "var(--text-secondary)",
    maxWidth: 560,
    margin: "10px auto 0",
    fontSize: 14.5,
    lineHeight: 1.6,
  },
  main: { flex: 1, padding: "0 24px 64px", display: "flex", flexDirection: "column", gap: 28 },
  errorBox: {
    maxWidth: 760, margin: "24px auto 0", textAlign: "center",
    background: "var(--surface)", border: "1px solid var(--critical)",
    borderRadius: "var(--radius)", padding: "24px",
  },
  errorTitle: { color: "var(--critical)", fontFamily: "var(--font-mono)", fontWeight: 700 },
  errorText: { color: "var(--text-secondary)", fontSize: 13, margin: "8px 0 16px" },
  retryButton: {
    background: "transparent", border: "1px solid var(--border)",
    color: "var(--text-primary)", borderRadius: 4, padding: "8px 16px", fontSize: 13,
  },
  results: { maxWidth: 900, width: "100%", margin: "0 auto", display: "flex", flexDirection: "column", gap: 24 },
  resultsHeader: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 12 },
  resultUrl: { fontFamily: "var(--font-mono)", fontSize: 16, fontWeight: 600, wordBreak: "break-all" },
  resultMeta: { fontSize: 12.5, color: "var(--text-dim)", marginTop: 2 },
  actions: { display: "flex", gap: 10 },
  pdfButton: {
    background: "transparent", border: "1px solid var(--accent)", color: "var(--accent)",
    borderRadius: 4, padding: "8px 14px", fontSize: 13, fontFamily: "var(--font-mono)",
  },
  newScanButton: {
    background: "var(--surface-raised)", border: "1px solid var(--border)",
    color: "var(--text-primary)", borderRadius: 4, padding: "8px 14px", fontSize: 13,
  },
  overviewRow: {
    display: "flex", gap: 28, alignItems: "center", flexWrap: "wrap",
    background: "var(--surface)", border: "1px solid var(--border)",
    borderRadius: "var(--radius)", padding: 24,
  },
  summaryLabel: {
    fontFamily: "var(--font-mono)", fontSize: 11, color: "var(--text-dim)",
    textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 8,
  },
  summaryText: { fontSize: 14, lineHeight: 1.65, color: "var(--text-primary)", flex: 1, minWidth: 240 },
  summaryBox: { flex: 1, minWidth: 280 },
  findingsHeader: { display: "flex", justifyContent: "space-between", alignItems: "center" },
  findingsTitle: { fontFamily: "var(--font-mono)", fontSize: 13, color: "var(--text-secondary)", textTransform: "uppercase", letterSpacing: "0.04em" },
  clearFilter: { background: "transparent", border: "none", color: "var(--accent)", fontSize: 12, fontFamily: "var(--font-mono)" },
  footer: {
    textAlign: "center", padding: "20px 24px 32px", fontSize: 11.5,
    color: "var(--text-dim)", fontFamily: "var(--font-mono)",
  },
};
