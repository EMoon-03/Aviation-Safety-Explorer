"use client";

import { Suspense, useCallback, useEffect, useState, type FormEvent } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { api, causeName, type CauseCount, type Meta, type ReportSummary } from "@/lib/api";
import { ResultItem } from "@/components/ResultItem";
import { CauseLegend } from "@/components/CauseTag";

const EXAMPLES = ["engine lost power after takeoff", "fuel exhaustion", "landing gear failed to extend", "icing in cloud"];
const FILTER_KEYS = ["source", "cause", "aircraft", "year_from", "year_to"] as const;
const PAGE = 20;

type Params = Record<string, string>;

function readParams(sp: URLSearchParams): Params {
  const p: Params = {};
  for (const k of ["q", ...FILTER_KEYS]) {
    const v = sp.get(k);
    if (v) p[k] = v;
  }
  return p;
}

function SearchPage() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const params = readParams(new URLSearchParams(searchParams.toString()));

  const [draft, setDraft] = useState(params.q ?? "");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [causes, setCauses] = useState<CauseCount[]>([]);
  const [results, setResults] = useState<ReportSummary[] | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [tookMs, setTookMs] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const key = searchParams.toString();

  useEffect(() => {
    api.meta().then(setMeta).catch(() => {});
    api.causes().then(setCauses).catch(() => {});
  }, []);

  useEffect(() => {
    setDraft(params.q ?? "");
    setError(null);
    setResults(null);
    api
      .search({ ...params, limit: PAGE })
      .then((r) => {
        setResults(r.results);
        setHasMore(r.has_more);
        setTookMs(r.took_ms);
      })
      .catch((e: Error) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const update = useCallback(
    (changes: Params) => {
      const next = { ...params, ...changes };
      const qs = new URLSearchParams();
      for (const [k, v] of Object.entries(next)) if (v) qs.set(k, v);
      router.replace(`${pathname}${qs.size ? `?${qs}` : ""}`, { scroll: false });
    },
    [params, pathname, router],
  );

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    update({ q: draft.trim() });
  };

  const loadMore = async () => {
    if (!results) return;
    setLoadingMore(true);
    try {
      const r = await api.search({ ...params, limit: PAGE, offset: results.length });
      setResults([...results, ...r.results]);
      setHasMore(r.has_more);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoadingMore(false);
    }
  };

  const filtered = FILTER_KEYS.some((k) => params[k]);
  const years = meta?.first_date && meta?.last_date
    ? `${meta.first_date.slice(0, 4)} to ${meta.last_date.slice(0, 4)}` : null;

  return (
    <>
      <section className={params.q ? "hero compact" : "hero"}>
        <h1>What went wrong, and has it happened before?</h1>
        <p className="lede">
          Search thousands of aviation accident and incident reports. Find similar events, see what caused
          them, and spot causes that are on the rise.
        </p>
        <form className="search-form" role="search" onSubmit={onSubmit}>
          <label htmlFor="q" className="visually-hidden">Search reports</label>
          <input
            id="q"
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Describe what happened, e.g. oil pressure dropped in cruise"
            maxLength={300}
          />
          <button type="submit">Search</button>
        </form>
        <div className="examples">
          <span>Try</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} type="button" onClick={() => update({ q: ex })}>{ex}</button>
          ))}
        </div>
        {meta && (
          <p className="stats-line">
            <strong>{(meta.reports.ntsb ?? 0).toLocaleString()}</strong> NTSB accident reports
            {meta.reports.asrs ? (
              <> and <strong>{meta.reports.asrs.toLocaleString()}</strong> NASA incident reports</>
            ) : null}
            {years ? `, ${years}` : ""}.
          </p>
        )}
      </section>

      <section aria-label="Filters" className="filters">
        <label className="field">
          Source
          <select value={params.source ?? ""} onChange={(e) => update({ source: e.target.value })}>
            <option value="">All reports</option>
            <option value="ntsb">NTSB accidents</option>
            <option value="asrs">NASA incident reports</option>
          </select>
        </label>
        <label className="field field-wide">
          Cause
          <select value={params.cause ?? ""} onChange={(e) => update({ cause: e.target.value })}>
            <option value="">Any cause</option>
            {causes.map((c) => (
              <option key={c.label} value={c.label}>{causeName(c.label)}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Aircraft
          <input
            type="text"
            defaultValue={params.aircraft ?? ""}
            key={`aircraft-${params.aircraft ?? ""}`}
            placeholder="e.g. Cessna"
            maxLength={100}
            onBlur={(e) => e.target.value.trim() !== (params.aircraft ?? "") && update({ aircraft: e.target.value.trim() })}
            onKeyDown={(e) => e.key === "Enter" && update({ aircraft: e.currentTarget.value.trim() })}
          />
        </label>
        <label className="field">
          From year
          <input type="number" inputMode="numeric" min={1960} max={2100} defaultValue={params.year_from ?? ""}
            key={`yf-${params.year_from ?? ""}`}
            onBlur={(e) => e.target.value !== (params.year_from ?? "") && update({ year_from: e.target.value })} />
        </label>
        <label className="field">
          To year
          <input type="number" inputMode="numeric" min={1960} max={2100} defaultValue={params.year_to ?? ""}
            key={`yt-${params.year_to ?? ""}`}
            onBlur={(e) => e.target.value !== (params.year_to ?? "") && update({ year_to: e.target.value })} />
        </label>
      </section>

      <div className="result-meta" aria-live="polite">
        <span>
          {results === null
            ? "Searching…"
            : params.q
              ? `Best matches for “${params.q}”${tookMs !== null ? `, found in ${tookMs.toFixed(1)} ms` : ""}`
              : "Most recent reports"}
        </span>
        {filtered && (
          <button className="text-button" type="button"
            onClick={() => update(Object.fromEntries(FILTER_KEYS.map((k) => [k, ""])))}>
            Clear filters
          </button>
        )}
      </div>

      {error && <p className="error">Search failed: {error}. Try again in a moment.</p>}

      {results && results.length === 0 && (
        <div className="empty">
          <p>No reports match{params.q ? ` “${params.q}”` : ""} with these filters.</p>
          <p>Try fewer words, a broader year range, or clear the filters.</p>
        </div>
      )}

      {results && results.length > 0 && (
        <>
          <CauseLegend />
          <ul className="results">
            {results.map((r) => <ResultItem key={r.report_id} r={r} />)}
          </ul>
          {hasMore && (
            <button className="button" type="button" onClick={loadMore} disabled={loadingMore}
              style={{ borderRadius: 4, padding: "0.6rem 1.2rem" }}>
              {loadingMore ? "Loading…" : "Show more reports"}
            </button>
          )}
        </>
      )}
    </>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<p className="loading">Loading…</p>}>
      <SearchPage />
    </Suspense>
  );
}
