import type { TrendPoint } from "@/lib/api";

const W = 960;
const H = 320;
const PAD = { top: 16, right: 16, bottom: 34, left: 44 };

const monthIndex = (m: string) => Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - 1;

// Monthly share of reports (ink), its 3-sigma upper control limit (dashed blue),
// the long-run average (thin line), and months above the limit (magenta).
// The x axis is real time: months that were left out show as gaps in the lines.
export function TrendChart({ points, baseline }: { points: TrendPoint[]; baseline: number | null }) {
  if (points.length < 2) return null;
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const first = monthIndex(points[0].month);
  const span = Math.max(1, monthIndex(points[points.length - 1].month) - first);
  const yMax = Math.min(1, Math.max(...points.map((p) => Math.max(p.share, p.ucl))) * 1.08);
  const xm = (m: string) => PAD.left + ((monthIndex(m) - first) / span) * innerW;
  const y = (v: number) => PAD.top + innerH - (v / yMax) * innerH;

  // Start a new segment wherever a month is missing, so gaps aren't drawn as data.
  const line = (value: (p: TrendPoint) => number) =>
    points
      .map((p, i) => {
        const gap = i === 0 || monthIndex(p.month) - monthIndex(points[i - 1].month) > 1;
        return `${gap ? "M" : "L"}${xm(p.month).toFixed(1)},${y(value(p)).toFixed(1)}`;
      })
      .join("");

  const step = yMax > 0.6 ? 0.25 : yMax > 0.3 ? 0.1 : 0.05;
  const ticks: number[] = [];
  for (let t = 0; t <= yMax + 1e-9; t += step) ticks.push(t);

  const firstYear = Number(points[0].month.slice(0, 4));
  const lastYear = Number(points[points.length - 1].month.slice(0, 4));
  const yearStep = Math.max(1, Math.ceil((lastYear - firstYear + 1) / 10));
  const years: number[] = [];
  for (let yr = firstYear; yr <= lastYear; yr += yearStep) years.push(yr);

  const flagged = points.filter((p) => p.flagged).length;
  const label = `Monthly share of reports with this cause, ${firstYear} to ${lastYear}; ${flagged} months above the control limit.`;

  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke="var(--line)" strokeWidth={t === 0 ? 1.2 : 0.6} />
          <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end">{Math.round(t * 100)}%</text>
        </g>
      ))}
      {years.map((yr) => {
        const x = xm(`${yr}-01`);
        return x >= PAD.left - 1 ? <text key={yr} x={x} y={H - 10} textAnchor="middle">{yr}</text> : null;
      })}
      {baseline !== null && (
        <line x1={PAD.left} x2={W - PAD.right} y1={y(baseline)} y2={y(baseline)} stroke="var(--ink-soft)" strokeWidth={1} />
      )}
      <path d={line((p) => p.ucl)} fill="none" stroke="var(--blue)" strokeWidth={1.5} strokeDasharray="5 4" />
      <path d={line((p) => p.share)} fill="none" stroke="var(--ink)" strokeWidth={1.6} strokeLinejoin="round" />
      {points.map((p) =>
        p.flagged ? (
          <circle key={p.month} cx={xm(p.month)} cy={y(p.share)} r={5.5} fill="var(--magenta)" stroke="var(--paper)" strokeWidth={1.5}>
            <title>{`${p.month}: ${Math.round(p.share * 100)}% of ${p.n} reports, limit ${Math.round(p.ucl * 100)}%`}</title>
          </circle>
        ) : null,
      )}
    </svg>
  );
}
