// Applications over time: a quiet area chart (2px line, 12% fill, no grid lines).
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Dashboard } from "../../api";

const LINE = "var(--status-applied-dot)";

export function AppliedChart({ series }: { series: Dashboard["series"] }) {
  const data = series.points.map((p) => ({
    label: new Date(p.start + "T00:00:00").toLocaleDateString(undefined, {
      day: "numeric",
      month: "short",
    }),
    count: p.count,
  }));
  const per = series.bucket === "day" ? "day" : "week from";

  return (
    <div className="h-48">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -24 }}>
          <XAxis dataKey="label" tickLine={false} axisLine={false}
            tick={{ fontSize: 11, fill: "var(--ink-muted)" }} interval="preserveStartEnd" />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false}
            tick={{ fontSize: 11, fill: "var(--ink-muted)", fontFamily: "var(--font-numbers)" }} />
          <Tooltip
            formatter={(v) => [v, "Applied"]}
            labelFormatter={(l) => `${per === "day" ? "" : "Week from "}${l}`}
            contentStyle={{ borderRadius: 8, border: "1px solid var(--border)", fontSize: 12 }}
          />
          <Area type="monotone" dataKey="count" stroke={LINE} strokeWidth={2}
            fill={LINE} fillOpacity={0.12} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
