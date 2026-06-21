import { useState } from "react";
import type { Category } from "../types/audit";

interface Props {
  onSubmit: (url: string, maxPages: number, categories: Category[]) => void;
  disabled: boolean;
}

const ALL_CATEGORIES: { id: Category; label: string }[] = [
  { id: "performance", label: "Performance" },
  { id: "security", label: "Security" },
  { id: "seo", label: "SEO" },
  { id: "accessibility", label: "Accessibility" },
  { id: "links", label: "Link Health" },
];

export default function ScanCommandBar({ onSubmit, disabled }: Props) {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(10);
  const [categories, setCategories] = useState<Category[]>(
    ALL_CATEGORIES.map((c) => c.id)
  );
  const [touched, setTouched] = useState(false);

  const isValid = /^https?:\/\/.+\..+/.test(url.trim());

  function toggleCategory(id: Category) {
    setCategories((prev) =>
      prev.includes(id) ? prev.filter((c) => c !== id) : [...prev, id]
    );
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!isValid || categories.length === 0 || disabled) return;
    onSubmit(url.trim(), maxPages, categories);
  }

  return (
    <form onSubmit={handleSubmit} style={styles.wrap}>
      <div style={styles.barRow}>
        <span style={styles.prompt}>$</span>
        <input
          style={styles.input}
          placeholder="paste a website url to scan — https://example.com"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          disabled={disabled}
          spellCheck={false}
          autoComplete="off"
        />
        <button
          type="submit"
          style={{
            ...styles.scanButton,
            ...(disabled ? styles.scanButtonDisabled : {}),
          }}
          disabled={disabled}
        >
          {disabled ? "scanning…" : "run audit →"}
        </button>
      </div>

      {touched && !isValid && (
        <div style={styles.error}>enter a full url starting with http:// or https://</div>
      )}

      <div style={styles.optionsRow}>
        <div style={styles.optionGroup}>
          <span style={styles.optionLabel}>checks:</span>
          {ALL_CATEGORIES.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => toggleCategory(cat.id)}
              disabled={disabled}
              style={{
                ...styles.chip,
                ...(categories.includes(cat.id) ? styles.chipActive : {}),
              }}
            >
              {cat.label}
            </button>
          ))}
        </div>

        <div style={styles.optionGroup}>
          <span style={styles.optionLabel}>max pages:</span>
          <input
            type="number"
            min={1}
            max={50}
            value={maxPages}
            onChange={(e) => setMaxPages(Number(e.target.value))}
            disabled={disabled}
            style={styles.pageInput}
          />
        </div>
      </div>
    </form>
  );
}

const styles: Record<string, React.CSSProperties> = {
  wrap: { width: "100%", maxWidth: 760, margin: "0 auto" },
  barRow: {
    display: "flex",
    alignItems: "center",
    gap: 10,
    background: "var(--surface)",
    border: "1px solid var(--border)",
    borderRadius: "var(--radius)",
    padding: "14px 16px",
    boxShadow: "0 0 0 1px rgba(56,189,248,0.06), 0 8px 30px rgba(0,0,0,0.35)",
  },
  prompt: {
    fontFamily: "var(--font-mono)",
    color: "var(--accent)",
    fontSize: 18,
    fontWeight: 600,
  },
  input: {
    flex: 1,
    background: "transparent",
    border: "none",
    color: "var(--text-primary)",
    fontFamily: "var(--font-mono)",
    fontSize: 15,
    outline: "none",
  },
  scanButton: {
    background: "var(--accent)",
    color: "#031018",
    border: "none",
    borderRadius: 4,
    padding: "10px 18px",
    fontFamily: "var(--font-mono)",
    fontWeight: 600,
    fontSize: 13,
    whiteSpace: "nowrap",
  },
  scanButtonDisabled: {
    background: "var(--border)",
    color: "var(--text-dim)",
    cursor: "not-allowed",
  },
  error: {
    color: "var(--critical)",
    fontSize: 12,
    fontFamily: "var(--font-mono)",
    marginTop: 8,
    paddingLeft: 4,
  },
  optionsRow: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 14,
    flexWrap: "wrap",
    gap: 12,
  },
  optionGroup: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    flexWrap: "wrap",
  },
  optionLabel: {
    fontFamily: "var(--font-mono)",
    fontSize: 11,
    color: "var(--text-dim)",
    textTransform: "uppercase",
    letterSpacing: "0.05em",
  },
  chip: {
    background: "transparent",
    border: "1px solid var(--border)",
    color: "var(--text-secondary)",
    borderRadius: 999,
    padding: "5px 12px",
    fontSize: 12,
    fontFamily: "var(--font-sans)",
    transition: "all 0.15s",
  },
  chipActive: {
    background: "rgba(56,189,248,0.12)",
    border: "1px solid var(--accent)",
    color: "var(--accent)",
  },
  pageInput: {
    width: 56,
    background: "var(--surface-raised)",
    border: "1px solid var(--border)",
    borderRadius: 4,
    color: "var(--text-primary)",
    fontFamily: "var(--font-mono)",
    fontSize: 13,
    padding: "4px 8px",
  },
};
