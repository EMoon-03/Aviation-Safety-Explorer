// Typed client for the FastAPI backend. In production the site and API share an
// origin; for local frontend dev set NEXT_PUBLIC_API_BASE=http://localhost:8000.

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export type Source = "ntsb" | "asrs";

export interface ReportSummary {
  report_id: string;
  source: Source;
  event_date: string | null;
  aircraft: string | null;
  cause: string | null;
  cause_kind: "official" | "predicted" | null;
  confidence: number | null;
  uncertain: boolean;
  snippet: string;
  score: number | null;
}

export interface ReportDetail extends ReportSummary {
  narrative: string;
  synopsis: string | null;
  similar: ReportSummary[];
}

export interface SearchResponse {
  query: string;
  results: ReportSummary[];
  has_more: boolean;
  took_ms: number;
}

export interface Meta {
  demo: boolean;
  engine: string;
  reports: Partial<Record<Source, number>>;
  first_date: string | null;
  last_date: string | null;
  model: { model_version: string; trained_at: string; accuracy: number; macro_f1: number; n_test: number } | null;
  last_ingest: string | null;
}

export interface CauseCount {
  label: string;
  official: number;
  predicted: number;
}

export interface TrendPoint {
  month: string;
  n: number;
  count: number;
  share: number;
  ucl: number;
  flagged: boolean;
}

export interface TrendResponse {
  cause: string;
  source: Source;
  points: TrendPoint[];
  baseline: number | null;
}

async function get<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  }
  const url = `${BASE}${path}${qs.size ? `?${qs}` : ""}`;
  const res = await fetch(url);
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(detail?.detail ? String(detail.detail) : `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  meta: () => get<Meta>("/api/meta"),
  causes: () => get<CauseCount[]>("/api/causes"),
  search: (p: Record<string, string | number | undefined>) => get<SearchResponse>("/api/search", p),
  report: (id: string) => get<ReportDetail>(`/api/reports/${encodeURIComponent(id)}`),
  trends: (cause: string, source: Source) => get<TrendResponse>("/api/trends", { cause, source }),
};

// "Aircraft-Aircraft power plant" -> "Aircraft power plant";
// "Environmental issues-Conditions/weather/phenomena" -> "Conditions, weather, phenomena".
export function causeName(label: string): string {
  const parts = label.split("-");
  const leaf = parts.length > 1 ? parts.slice(1).join("-") : label;
  return leaf.replaceAll("/", ", ");
}

export function causeGroup(label: string): string {
  return label.split("-")[0];
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// ASRS dates are month precision (stored as the 1st), so show month and year only.
export function formatDate(iso: string | null, source?: Source): string {
  if (!iso) return "Date unknown";
  const [y, m, d] = iso.split("-").map(Number);
  if (source === "asrs") return `${MONTHS[m - 1]} ${y}`;
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

export const SOURCE_NAMES: Record<Source, string> = {
  ntsb: "NTSB accident report",
  asrs: "NASA ASRS incident report",
};
