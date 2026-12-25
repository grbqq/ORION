import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

interface Row {
  status: string;
  label: string;
  count: number;
}

interface ResearchStatusChartProps {
  rows: Row[];
}

const BAR_COLORS: Record<string, string> = {
  DRAFT: 'var(--chart-6)',
  PLANNED: 'var(--chart-2)',
  RUNNING: 'var(--chart-1)',
  REVIEWING: 'var(--chart-3)',
  PAUSED: 'var(--chart-6)',
  COMPLETED: 'var(--chart-4)',
  FAILED: 'var(--danger)',
  CANCELLED: 'var(--chart-6)',
};

/**
 * Lazy-loaded research status distribution. Axis labels are text, so the chart
 * never relies on color alone; a screen-reader table accompanies the SVG.
 */
export default function ResearchStatusChart({ rows }: ResearchStatusChartProps) {
  const summary = rows.map((row) => `${row.label}: ${row.count}`).join(', ');
  return (
    <div>
      <div role="img" aria-label={`Research status distribution. ${summary}.`} className="h-[260px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid horizontal={false} stroke="rgb(var(--line))" />
            <XAxis
              type="number"
              allowDecimals={false}
              tick={{ fontSize: 11, fill: 'rgb(var(--muted))' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="label"
              width={92}
              tick={{ fontSize: 11, fill: 'rgb(var(--ink-soft))' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              cursor={{ fill: 'rgb(var(--line) / 0.35)' }}
              contentStyle={{
                backgroundColor: 'rgb(var(--surface-raised))',
                border: '1px solid rgb(var(--line))',
                borderRadius: 8,
                fontSize: 12,
                color: 'rgb(var(--ink))',
                boxShadow: '0 8px 24px -12px rgb(9 20 18 / 0.25)',
              }}
              labelStyle={{ color: 'rgb(var(--ink))', fontWeight: 600 }}
              itemStyle={{ color: 'rgb(var(--ink-soft))' }}
              formatter={(value: unknown) => [String(value ?? ''), 'Research'] as [string, string]}
            />
            <Bar dataKey="count" name="Research" barSize={16} radius={[0, 4, 4, 0]} isAnimationActive={false}>
              {rows.map((row) => (
                <Cell key={row.status} fill={BAR_COLORS[row.status] ?? 'var(--chart-6)'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Research investigations by lifecycle status</caption>
        <thead>
          <tr>
            <th scope="col">Status</th>
            <th scope="col">Count</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.status}>
              <td>{row.label}</td>
              <td>{row.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
