import { useQuery } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '@/lib/api';
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '@/components/ui/chart';
import { DataCard } from '@/components/data-card';
import type { Analytics, Charts } from './employer-types';

/* The same colours as the staff overview, so both dashboards read alike. */
const GROUP_COLORS = ['#1b84ff', '#f1416c', '#7239ea', '#8c8c9a'];
const pairConfig: ChartConfig = {
  referred: { label: 'Referred', color: '#1b84ff' },
  placed: { label: 'Placed', color: '#17c653' },
};
const countConfig: ChartConfig = {
  count: { label: 'Referrals', color: '#1b84ff' },
};

const plural = (n: number, one: string, many = `${one}s`) =>
  `${n} ${n === 1 ? one : many}`;

/** The numbers behind a chart, for screen readers. The chart itself is hidden from them. */
function NumbersTable({
  caption,
  head,
  rows,
}: {
  caption: string;
  head: string[];
  rows: (string | number)[][];
}) {
  return (
    <table className="sr-only">
      <caption>{caption}</caption>
      <thead>
        <tr>
          {head.map((h) => (
            <th key={h} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((r, ri) => (
          <tr key={ri}>
            {r.map((c, i) =>
              i === 0 ? (
                <th key={i} scope="row">
                  {c}
                </th>
              ) : (
                <td key={i}>{c}</td>
              ),
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Who has been placed with the company, by gender, once enough people have been. */
function PeoplePlaced({ split }: { split: Charts['people_placed'] }) {
  if (!split.shown) {
    return (
      <p className="p-5 text-sm text-muted-foreground">
        {split.total === 0
          ? 'No one has been placed with you yet.'
          : `${plural(split.total, 'person has', 'people have')} been placed with you so far. ` +
            `This split is shown once at least ${split.min_people} people have been, so it never points at one person.`}
      </p>
    );
  }
  const config: ChartConfig = Object.fromEntries(
    split.groups.map((g, i) => [
      g.key,
      { label: g.label, color: GROUP_COLORS[i % GROUP_COLORS.length] },
    ]),
  );
  return (
    <div className="p-5">
      {/* The list below gives the same numbers in words, so the ring is decoration. */}
      <ChartContainer
        aria-hidden="true"
        config={config}
        className="mx-auto aspect-square h-48"
      >
        <PieChart accessibilityLayer={false}>
          <ChartTooltip content={<ChartTooltipContent hideLabel />} />
          <Pie
            rootTabIndex={-1}
            data={split.groups}
            dataKey="count"
            nameKey="label"
            innerRadius="60%"
            outerRadius="90%"
            paddingAngle={2}
            strokeWidth={0}
          >
            {split.groups.map((g, i) => (
              <Cell key={g.key} fill={GROUP_COLORS[i % GROUP_COLORS.length]} />
            ))}
          </Pie>
        </PieChart>
      </ChartContainer>
      <div className="-mt-1 text-center text-xs text-muted-foreground">
        {plural(split.total, 'person', 'people')} placed
      </div>
      <ul className="mt-4 divide-y text-sm" aria-label="People placed with you">
        {split.groups.map((g, i) => (
          <li
            key={g.key}
            className="flex items-center justify-between gap-3 py-2"
          >
            <span className="flex items-center gap-2">
              <span
                aria-hidden
                className="size-2.5 rounded-full"
                style={{ background: GROUP_COLORS[i % GROUP_COLORS.length] }}
              />
              {g.label}
            </span>
            <span className="tabular-nums">
              {g.count} ({Math.round((g.count / split.total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
      {split.groups.some((g) => g.key === 'small_groups') && (
        <p className="mt-2 text-xs text-muted-foreground">
          Groups of fewer than {split.small_group} people are combined.
        </p>
      )}
    </div>
  );
}

/** Loads the charts in their own request, so the dashboard figures never wait for them.
 * While they load, or if they fail, the dashboard simply shows no charts. */
export function EmployerChartsPanel() {
  const q = useQuery({
    queryKey: ['employer-analytics'],
    queryFn: () => api<Analytics>('/employer/analytics'),
  });
  const a = q.data;
  if (!a?.can.referrals || !a.trend) return null;
  return <EmployerCharts charts={a as Charts} />;
}

/** Charts from the company's own referrals and hires. Counts only. */
export function EmployerCharts({ charts }: { charts: Charts }) {
  const c = charts;
  const referred = c.funnel.find((f) => f.key === 'referred')?.count ?? 0;
  if (referred === 0 && c.hires_total === 0) return null;
  const d = c.decision;
  const decisionNote =
    d.decided === 0
      ? 'No referral has been decided yet.'
      : d.median_days === null
        ? `${plural(d.decided, 'referral')} decided. A typical time is shown from ${d.min_for_median}.`
        : `Typically ${plural(d.median_days, 'day')}, over ${plural(d.decided, 'decided referral')}.`;

  return (
    <section aria-labelledby="charts-title" className="space-y-5">
      <h2 id="charts-title" className="text-base font-semibold">
        Your hiring at a glance
      </h2>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <DataCard
            title="Referred and placed, by month"
            description="The last 12 months. Each person placed with you counts once, in the month they were first placed."
          >
            <ChartContainer
              aria-hidden="true"
              config={pairConfig}
              className="aspect-auto h-64 w-full p-4"
            >
              <BarChart data={c.trend} accessibilityLayer={false}>
                <CartesianGrid vertical={false} strokeOpacity={0.2} />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <Legend />
                <Bar
                  dataKey="referred"
                  name="Referred"
                  fill="var(--color-referred)"
                  radius={[3, 3, 0, 0]}
                />
                <Bar
                  dataKey="placed"
                  name="Placed"
                  fill="var(--color-placed)"
                  radius={[3, 3, 0, 0]}
                />
              </BarChart>
            </ChartContainer>
            <NumbersTable
              caption="Referred and placed, by month"
              head={['Month', 'Referred', 'Placed']}
              rows={c.trend.map((m) => [m.label, m.referred, m.placed])}
            />
          </DataCard>
        </div>
        <DataCard
          title="People placed with you"
          description="By gender, everyone placed with you so far."
        >
          <PeoplePlaced split={c.people_placed} />
        </DataCard>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <DataCard
          title="How far referrals get"
          description="Everyone referred to you, by the furthest step they reached."
        >
          <ChartContainer
            aria-hidden="true"
            config={countConfig}
            className="aspect-auto h-56 w-full p-4"
          >
            <BarChart
              data={c.funnel}
              layout="vertical"
              accessibilityLayer={false}
              margin={{ right: 24 }}
            >
              <CartesianGrid horizontal={false} strokeOpacity={0.2} />
              <XAxis type="number" allowDecimals={false} hide />
              <YAxis
                type="category"
                dataKey="label"
                width={90}
                tick={{ fontSize: 11 }}
              />
              <ChartTooltip content={<ChartTooltipContent hideLabel />} />
              <Bar
                dataKey="count"
                fill="var(--color-count)"
                radius={[0, 3, 3, 0]}
                label={{ position: 'right', fontSize: 11 }}
              />
            </BarChart>
          </ChartContainer>
          <NumbersTable
            caption="How far referrals get"
            head={['Step', 'Referrals']}
            rows={c.funnel.map((f) => [f.label, f.count])}
          />
        </DataCard>

        <DataCard
          title="Time from referral to decision"
          description={decisionNote}
        >
          {d.decided > 0 && (
            <>
              <ChartContainer
                aria-hidden="true"
                config={countConfig}
                className="aspect-auto h-56 w-full p-4"
              >
                <BarChart data={d.buckets} accessibilityLayer={false}>
                  <CartesianGrid vertical={false} strokeOpacity={0.2} />
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <ChartTooltip content={<ChartTooltipContent hideLabel />} />
                  <Bar
                    dataKey="count"
                    name="Referrals"
                    fill="var(--color-count)"
                    radius={[3, 3, 0, 0]}
                  />
                </BarChart>
              </ChartContainer>
              <NumbersTable
                caption="Time from referral to decision"
                head={['Time taken', 'Referrals']}
                rows={d.buckets.map((b) => [b.label, b.count])}
              />
            </>
          )}
          {d.undecided > 0 && (
            <p className="px-5 pb-4 text-xs text-muted-foreground">
              {plural(d.undecided, 'referral is', 'referrals are')} still
              waiting for a decision.
            </p>
          )}
        </DataCard>
      </div>

      {c.by_opportunity.length > 0 && (
        <DataCard
          title="Referred and placed, by opportunity"
          description={
            c.more_opportunities > 0
              ? `Your ${c.by_opportunity.length} busiest opportunities. ${plural(c.more_opportunities, 'other')} not shown.`
              : 'Every opportunity that has had referrals.'
          }
        >
          <ChartContainer
            aria-hidden="true"
            config={pairConfig}
            className="aspect-auto w-full p-4"
            style={{ height: 80 + c.by_opportunity.length * 44 }}
          >
            <BarChart
              data={c.by_opportunity}
              layout="vertical"
              accessibilityLayer={false}
            >
              <CartesianGrid horizontal={false} strokeOpacity={0.2} />
              <XAxis
                type="number"
                allowDecimals={false}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                type="category"
                dataKey="opportunity"
                width={140}
                tick={{ fontSize: 11 }}
              />
              <ChartTooltip content={<ChartTooltipContent />} />
              <Legend />
              <Bar
                dataKey="referred"
                name="Referred"
                fill="var(--color-referred)"
                radius={[0, 3, 3, 0]}
              />
              <Bar
                dataKey="placed"
                name="Placed"
                fill="var(--color-placed)"
                radius={[0, 3, 3, 0]}
              />
            </BarChart>
          </ChartContainer>
          <NumbersTable
            caption="Referred and placed, by opportunity"
            head={['Opportunity', 'Referred', 'Placed']}
            rows={c.by_opportunity.map((o) => [
              o.opportunity,
              o.referred,
              o.placed,
            ])}
          />
        </DataCard>
      )}
    </section>
  );
}
