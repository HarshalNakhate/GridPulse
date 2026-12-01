import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { Building2, Gauge, DollarSign, TrendingUp } from 'lucide-react';
import { api } from '../api/client';

const FAC_COLORS = {
  'Main Manufacturing Plant': '#38BDF8',
  'North Cold-Storage Hub': '#2DD4BF',
  'Corporate Tech Campus': '#FBC02D',
};

export default function CostComparisonView() {
  const [data, setData] = useState(null);
  const [metric, setMetric] = useState('total_cost');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getCostComparison()
      .then((res) => {
        if (active) setData(res);
      })
      .catch(console.error)
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const facilities = data?.facilities || [];
  const monthlySeries = data?.monthly_series || [];

  // Pivot monthly series by year_month
  const pivotedMap = new Map();
  monthlySeries.forEach((r) => {
    if (!pivotedMap.has(r.year_month)) {
      pivotedMap.set(r.year_month, { year_month: r.year_month });
    }
    pivotedMap.get(r.year_month)[r.facility_name] = r[metric];
  });
  const chartData = Array.from(pivotedMap.values());

  const portfolioKwh = facilities.reduce((a, f) => a + f.total_kwh, 0);
  const portfolioBill = facilities.reduce((a, f) => a + f.total_bill, 0);
  const portfolioDemandCost = facilities.reduce((a, f) => a + f.demand_charge, 0);
  const portfolioWaste = facilities.reduce((a, f) => a + f.anomaly_waste_cost, 0);

  return (
    <div className="space-y-5">
      {/* Portfolio Summary KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Portfolio Energy (2024–2026)</span>
            <TrendingUp className="w-4 h-4 text-[#38BDF8]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F4F4F5] mt-2">
            {(portfolioKwh / 1_000_000).toFixed(2)}M{' '}
            <span className="text-sm font-normal text-[#9CA3AF]">kWh</span>
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">3 Facilities · 15 Sub-Meters</div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Cumulative Utility Spend</span>
            <DollarSign className="w-4 h-4 text-[#2DD4BF]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F4F4F5] mt-2">
            ${(portfolioBill / 1_000_000).toFixed(2)}M
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">Base Energy + Peak Demand</div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Peak Demand Penalties</span>
            <Gauge className="w-4 h-4 text-[#FBC02D]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#FDE047] mt-2">
            ${(portfolioDemandCost / 1_000_000).toFixed(2)}M
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">
            {portfolioBill > 0 ? ((portfolioDemandCost / portfolioBill) * 100).toFixed(1) : 0}% of Total Utility Bill
          </div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Preventable Anomaly Waste</span>
            <Building2 className="w-4 h-4 text-[#E53935]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#FCA5A5] mt-2">
            ${portfolioWaste.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">Flagged by Isolation Forest + MAD</div>
        </div>
      </div>

      {/* Multi-Year Monthly Trend Chart */}
      <div className="telemetry-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
              Multi-Year Facility Trajectory (2024 – 2026)
            </h3>
            {loading && <span className="text-xs text-[#38BDF8]">Loading...</span>}
          </div>

          <div className="inline-flex rounded-md bg-[#18181B] p-1 border border-[#333338] text-xs">
            {[
              { id: 'total_cost', label: 'Monthly Bill ($)' },
              { id: 'monthly_kwh', label: 'Monthly kWh' },
              { id: 'peak_kw', label: 'Monthly Peak kW' },
            ].map((m) => (
              <button
                key={m.id}
                onClick={() => setMetric(m.id)}
                className={`px-3 py-1 rounded font-medium transition-colors ${
                  metric === m.id
                    ? 'bg-[#262629] text-[#F4F4F5] border border-[#44444B]'
                    : 'text-[#9CA3AF] hover:text-[#F4F4F5]'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <div className="h-[310px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 20, left: 10, bottom: 8 }}>
              <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="year_month" tick={{ fill: '#9CA3AF', fontSize: 11 }} interval={2} />
              <YAxis
                tick={{ fill: '#9CA3AF', fontSize: 11 }}
                tickFormatter={(v) =>
                  metric === 'total_cost'
                    ? `$${(v / 1000).toFixed(0)}k`
                    : metric === 'monthly_kwh'
                    ? `${(v / 1000).toFixed(0)}k`
                    : `${v.toLocaleString()}`
                }
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#18181B',
                  borderColor: '#333338',
                  borderRadius: 8,
                  fontSize: 12,
                }}
                formatter={(v) =>
                  metric === 'total_cost'
                    ? `$${Number(v).toLocaleString()}`
                    : `${Number(v).toLocaleString()}`
                }
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              {Object.entries(FAC_COLORS).map(([name, color]) => (
                <Line
                  key={name}
                  type="monotone"
                  dataKey={name}
                  stroke={color}
                  strokeWidth={2.2}
                  dot={false}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Facility Scorecard Table */}
      <div className="telemetry-card overflow-hidden">
        <div className="px-5 py-3 border-b border-[#333338]">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Facility Efficiency, Peak Demand & Cost Benchmark
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#18181B] text-[#9CA3AF] border-b border-[#333338]">
              <tr>
                <th className="py-3 px-4">Facility</th>
                <th className="py-3 px-4">Region</th>
                <th className="py-3 px-4 text-right">Total kWh</th>
                <th className="py-3 px-4 text-right">EUI (kWh/sqft)</th>
                <th className="py-3 px-4 text-right">Max Peak kW</th>
                <th className="py-3 px-4 text-right">Load Factor</th>
                <th className="py-3 px-4 text-right">Energy Cost</th>
                <th className="py-3 px-4 text-right">Demand Charge</th>
                <th className="py-3 px-4 text-right">Total Bill</th>
                <th className="py-3 px-4 text-right">Anomaly Waste</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2E2E32]">
              {facilities.map((f) => (
                <tr key={f.facility_id} className="hover:bg-[#262629]">
                  <td className="py-3 px-4 font-semibold text-[#F4F4F5]">{f.facility_name}</td>
                  <td className="py-3 px-4 text-[#9CA3AF]">{f.region}</td>
                  <td className="py-3 px-4 text-right font-mono text-[#D4D4D8]">
                    {f.total_kwh.toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#38BDF8]">
                    {f.eui_kwh_sqft.toFixed(1)}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#F4F4F5]">
                    {f.max_peak_kw.toLocaleString()} kW
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#7CB342]">
                    {f.avg_load_factor_pct.toFixed(1)}%
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#D4D4D8]">
                    ${f.base_energy_cost.toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#FDE047]">
                    ${f.demand_charge.toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono font-bold text-[#F4F4F5]">
                    ${f.total_bill.toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#FCA5A5]">
                    ${f.anomaly_waste_cost.toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
