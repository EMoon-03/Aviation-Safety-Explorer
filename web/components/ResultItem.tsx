import Link from "next/link";
import { CauseTag } from "./CauseTag";
import { formatDate, SOURCE_NAMES, type ReportSummary } from "@/lib/api";

export function ResultItem({ r, headingLevel = 2 }: { r: ReportSummary; headingLevel?: 2 | 3 }) {
  const Heading = headingLevel === 2 ? "h2" : "h3";
  const href = `/report/?id=${encodeURIComponent(r.report_id)}`;
  return (
    <li className="result" data-kind={r.cause_kind ?? "none"}>
      <Heading>
        <Link href={href}>{r.aircraft ?? "Unknown aircraft"}, {formatDate(r.event_date, r.source)}</Link>
      </Heading>
      <div className="facts">
        <CauseTag report={r} />
        <span>{SOURCE_NAMES[r.source]}</span>
      </div>
      <p className="snippet">{r.snippet}</p>
    </li>
  );
}
