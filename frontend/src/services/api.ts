import type { AuditReport, AuditProgressEvent, AuditRequestPayload } from "../types/audit";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export async function startAudit(payload: AuditRequestPayload): Promise<AuditReport> {
  const res = await fetch(`${API_BASE}/audits`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Failed to start audit (${res.status})`);
  }
  return res.json();
}

export async function getAudit(auditId: string): Promise<AuditReport> {
  const res = await fetch(`${API_BASE}/audits/${auditId}`);
  if (!res.ok) throw new Error(`Failed to fetch audit (${res.status})`);
  return res.json();
}

export function streamAuditProgress(
  auditId: string,
  onEvent: (event: AuditProgressEvent) => void,
  onError?: (err: Event) => void
): () => void {
  const source = new EventSource(`${API_BASE}/audits/${auditId}/stream`);

  source.onmessage = (e) => {
    try {
      const data: AuditProgressEvent = JSON.parse(e.data);
      onEvent(data);
      if (data.status === "completed" || data.status === "failed") {
        source.close();
      }
    } catch {
      // ignore malformed keep-alive frames
    }
  };

  source.onerror = (err) => {
    onError?.(err);
  };

  return () => source.close();
}

export function getPdfDownloadUrl(auditId: string): string {
  return `${API_BASE}/audits/${auditId}/pdf`;
}
