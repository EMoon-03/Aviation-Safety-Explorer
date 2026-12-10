import type { TrendPoint } from "@/lib/api";

const W = 960;
const H = 320;
const PAD = { top: 16, right: 16, bottom: 34, left: 44 };

// Monthly share of reports (ink), its 3-sigma upper control limit (dashed blue),
// the long-run average (thin line), and months above the limit (magenta).
export function TrendChart({ points, baseline }: { points: TrendPoint[]; baseline: number | null }) {
  if (points.length < 2) return null;
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const yMax = Math.min(1, Math.max(...points.map((p) => Math.max(p.share, p.ucl))) * 1.08);
  const x = (i: number) => PAD.left + (i / (points.length - 1)) * innerW;
  const y = (v: number) => PAD.top + innerH - (v / yMax) * innerH;
  const line = (vals: number[]) => vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");

  const step = yMax > 0.6 ? 0.25 : yMax > 0.3 ? 0.1 : 0.05;
  const ticks: number[] = [];
  for (let t = 0; t <= yMax + 1e-9; t += step) ticks.push(t);

  const yearTicks = points
    .map((p, i) => ({ i, year: p.month.slice(0, 4), month: p.month.slice(5) }))
    .filter((p, idx, arr) => idx === 0 || p.year !== arr[idx - 1].year);
  const everyN = Math.ceil(yearTicks.length / 12);

  const flagged = points.filter((p) => p.flagged).length;
  const label = `Monthly share of reports with this cause across ${points.length} months; ${flagged} months above the control limit.`;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeWidth={t === 0 ? 1.2 : 0.6} />
          <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end">{Math.round(t * 100)}%</text>
        </g>
      ))}
      {yearTicks.filter((_, k) => k % everyN === 0).map((t) => (
        <text key={t.year} x={x(t.i)} y={H - 10} textAnchor="middle">{t.year}</text>
      ))}
      {baseline !== null && (
        <line x1={PAD.left} x2={W - PAD.right} y1={y(baseline)} y2={y(baseline)} stroke="var(--ink-soft)" strokeWidth={1} />
      )}
      <path d={line(points.map((p) => p.ucl))} fill="none" stroke="var(--blue)" strokeWidth={1.5} strokeDasharray="5 4" />
      <path d={line(points.map((p) => p.share))} fill="none" stroke="var(--ink)" strokeWidth={1.6} strokeLinejoin="round" />
      {points.map((p, i) =>
        p.flagged ? (
          <circle key={p.month} cx={x(i)} cy={y(p.share)} r={5.5} fill="var(--magenta)" stroke="var(--paper)" strokeWidth={1.5}>
            <title>{`${p.month}: ${Math.round(p.share * 100)}% of ${p.n} reports, limit ${Math.round(p.ucl * 100)}%`}</title>
          </circle>
        ) : null,
      )}
    </svg>
  );
}
