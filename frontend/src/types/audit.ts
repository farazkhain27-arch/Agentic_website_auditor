export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Category = "performance" | "security" | "seo" | "accessibility" | "links";
export type AuditStatus =
  | "queued"
  | "crawling"
  | "analyzing"
  | "scoring"
  | "reporting"
  | "completed"
  | "failed";

export interface ScoredFinding {
  category: Category;
  check_id: string;
  title: string;
  severity: Severity;
  score_impact: number;
  description: string;
  recommendation: string;
  page_url?: string | null;
  evidence: Record<string, unknown>;
  rule_applied: string;
}

export interface CategoryScore {
  category: Category;
  score: number;
  grade: "A" | "B" | "C" | "D" | "F";
  findings_count: Record<Severity, number>;
  top_findings: ScoredFinding[];
}

export interface PageSnapshot {
  url: string;
  status_code?: number | null;
  load_time_ms?: number | null;
  html_size_bytes?: number | null;
  title?: string | null;
  meta_description?: string | null;
  h1_count: number;
  images_missing_alt: number;
  error?: string | null;
}

export interface AuditReport {
  audit_id: string;
  url: string;
  started_at: string;
  completed_at?: string | null;
  status: AuditStatus;
  overall_score?: number | null;
  overall_grade?: string | null;
  category_scores: CategoryScore[];
  pages_crawled: number;
  executive_summary?: string | null;
  pages: PageSnapshot[];
  error?: string | null;
}

export interface AuditProgressEvent {
  audit_id: string;
  status: AuditStatus;
  message: string;
  progress_pct: number;
  timestamp: string;
}

export interface AuditRequestPayload {
  url: string;
  max_pages: number;
  categories: Category[];
  respect_robots_txt: boolean;
}
