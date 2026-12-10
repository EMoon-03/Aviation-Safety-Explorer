"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api, causeGroup, formatDate, SOURCE_NAMES, type ReportDetail } from "@/lib/api";
import { CauseTag } from "@/components/CauseTag";
import { ResultItem } from "@/components/ResultItem";

function splitSentences(text: string): string[] {
  // Long narratives read better in paragraphs of a few sentences each.
  const sentences = text.match(/[^.!?]+[.!?]+(\s|$)/g) ?? [text];
  const paras: string[] = [];
  for (let i = 0; i < sentences.length; i += 4) paras.push(sentences.slice(i, i + 4).join("").trim());
  return paras;
}

function ReportView() {
  const id = useSearchParams().get("id");
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    setReport(null);
    setError(null);
    api.report(id).then(setReport).catch((e: Error) => setError(e.message));
    window.scrollTo(0, 0);
  }, [id]);

  if (!id) return <p className="empty">No report selected. <Link href="/">Search for reports</Link>.</p>;
  if (error) return <p className="error">Couldn’t load this report: {error}. <Link href="/">Back to search</Link>.</p>;
  if (!report) return <p className="loading">Loading report…</p>;

  const official = report.source === "ntsb";
  return (
    <>
      <article className="report">
        <div>
          <Link className="back" href="/">Back to search</Link>
          <h1>{report.aircraft ?? "Unknown aircraft"}, {formatDate(report.event_date, report.source)}</h1>
          <div className="narrative">
            {splitSentences(report.narrative).map((p, i) => <p key={i}>{p}</p>)}
          </div>
        </div>
        <aside>
          <dl>
            <div>
              <dt>Cause</dt>
              <dd><CauseTag report={report} /></dd>
            </div>
            {report.cause && (
              <div>
                <dt>Category</dt>
                <dd>{causeGroup(report.cause)}</dd>
              </div>
            )}
            {report.synopsis && (
              <div>
                <dt>{official ? "NTSB probable cause" : "Report synopsis"}</dt>
                <dd className="official-cause">{report.synopsis}</dd>
              </div>
            )}
            <div>
              <dt>Source</dt>
              <dd>{SOURCE_NAMES[report.source]}</dd>
            </div>
            <div>
              <dt>Report number</dt>
              <dd>{report.report_id.split(":")[1]}</dd>
            </div>
          </dl>
        </aside>
      </article>

      {report.similar.length > 0 && (
        <section>
          <h2 className="section-title">Similar reports</h2>
          <ul className="results">
            {report.similar.map((r) => <ResultItem key={r.report_id} r={r} headingLevel={3} />)}
          </ul>
        </section>
      )}
    </>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<p className="loading">Loading report…</p>}>
      <ReportView />
    </Suspense>
  );
}
