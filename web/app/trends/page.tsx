"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { api, causeName, type CauseCount, type Source, type TrendResponse } from "@/lib/api";
import { TrendChart } from "@/components/TrendChart";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];
const monthName = (m: string) => `${MONTHS[Number(m.slice(5)) - 1]} ${m.slice(0, 4)}`;

function TrendsView() {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();
  const [causes, setCauses] = useState<CauseCount[]>([]);
  const [data, setData] = useState<TrendResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cause = sp.get("cause") ?? causes[0]?.label ?? "";
  const source = (sp.get("source") as Source) || "ntsb";

  useEffect(() => {
    api.causes().then(setCauses).catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!cause) return;
    setData(null);
    setError(null);
    api.trends(cause, source).then(setData).catch((e: Error) => setError(e.message));
  }, [cause, source]);

  const set = (k: string, v: string) => {
    const qs = new URLSearchParams(sp.toString());
    qs.set(k, v);
    if (k === "source" || !qs.get("cause")) qs.set("cause", k === "cause" ? v : cause);
    router.replace(`${pathname}?${qs}`, { scroll: false });
  };

  const flagged = data?.points.filter((p) => p.flagged) ?? [];

  return (
    <>
      <section className="trends-head">
        <h1>Which causes are rising?</h1>
        <p>
          Each month, we compare a cause’s share of reports with its long-run average. A month is marked
          when the share rises above its control limit, which is set three standard deviations above the
          average and widens for months with few reports, so small months don’t raise false alarms.
          Recent months appear once most of their NTSB investigations have a cause.
        </p>
      </section>

      <section aria-label="Choose a cause" className="filters">
        <label className="field field-wide">
          Cause
          <select value={cause} onChange={(e) => set("cause", e.target.value)}>
            {causes.map((c) => <option key={c.label} value={c.label}>{causeName(c.label)}</option>)}
          </select>
        </label>
        <label className="field">
          Reports
          <select value={source} onChange={(e) => set("source", e.target.value)}>
            <option value="ntsb">NTSB accidents (official causes)</option>
            <option value="asrs">NASA incidents (predicted causes)</option>
          </select>
        </label>
      </section>

      {error && <p className="error">Couldn’t load trends: {error}.</p>}
      {!data && !error && <p className="loading">Loading trend…</p>}

      {data && data.points.length < 2 && (
        <p className="empty">Not enough monthly data for this cause yet. Months need at least 5 reports to be charted.</p>
      )}

      {data && data.points.length >= 2 && (
        <>
          <div className="legend">
            <span>Dark line: monthly share</span>
            <span style={{ color: "var(--blue)" }}>Dashed blue: control limit</span>
            <span>Thin line: average{data.baseline !== null ? `, ${(data.baseline * 100).toFixed(1)}%` : ""}</span>
            <span style={{ color: "var(--magenta)" }}>Dots: months above the limit</span>
          </div>
          <TrendChart points={data.points} baseline={data.baseline} />

          <h2 className="section-title">
            {flagged.length === 0
              ? "No months above the limit"
              : `${flagged.length} ${flagged.length === 1 ? "month" : "months"} above the limit`}
          </h2>
          {flagged.length > 0 && (
            <ul className="flag-list">
              {flagged.map((p) => (
                <li key={p.month}>
                  <span>{monthName(p.month)}</span>
                  <span>
                    {p.count} of {p.n} reports ({Math.round(p.share * 100)}%), limit {Math.round(p.ucl * 100)}%.{" "}
                    <Link href={`/?cause=${encodeURIComponent(data.cause)}&year_from=${p.month.slice(0, 4)}&year_to=${p.month.slice(0, 4)}${source === "asrs" ? "&source=asrs" : "&source=ntsb"}`}>
                      See reports
                    </Link>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<p className="loading">Loading…</p>}>
      <TrendsView />
    </Suspense>
  );
}
