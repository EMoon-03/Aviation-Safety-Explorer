import { causeGroup, causeName, type ReportSummary } from "@/lib/api";

export function CauseTag({ report }: { report: Pick<ReportSummary, "cause" | "cause_kind" | "confidence" | "uncertain"> }) {
  if (!report.cause || !report.cause_kind) {
    return <span className="cause" data-kind="predicted" data-uncertain="true">Cause not classified</span>;
  }
  const predicted = report.cause_kind === "predicted";
  const how = predicted
    ? `${report.uncertain ? "low-confidence guess" : "predicted"}, ${Math.round((report.confidence ?? 0) * 100)}%`
    : "NTSB finding";
  return (
    <span
      className="cause"
      data-kind={report.cause_kind}
      data-uncertain={report.uncertain ? "true" : "false"}
      title={causeGroup(report.cause)}
    >
      {causeName(report.cause)}
      <span className="how">{how}</span>
    </span>
  );
}

export function CauseLegend() {
  return (
    <div className="legend">
      <span className="cause" data-kind="official">
        Solid <span className="how">cause found by NTSB investigators</span>
      </span>
      <span className="cause" data-kind="predicted">
        Dashed <span className="how">cause predicted by the model</span>
      </span>
    </div>
  );
}
