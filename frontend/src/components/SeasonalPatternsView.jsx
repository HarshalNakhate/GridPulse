import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceArea,
} from 'recharts';
import { Sun, Snowflake, Leaf } from 'lucide-react';
import { api } from '../api/client';

export default function SeasonalPatternsView({ facilityId, facilityName }) {
  const [data, setData] = useState(null);
  const [dayType, setDayType] = useState('Weekday');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getSeasonalPatterns(facilityId)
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
  }, [facilityId]);

  const diurnalProfiles = data?.diurnal_profiles || [];
  const tariffMatrix = data?.tariff_cost_matrix || [];
  const schedules = data?.tariff_schedules || [];

  // Build 24h series pivoting Summer, Winter, Shoulder for selected dayType
  const hourlyMap = new Map();
  for (let h = 0; h < 24; h++) {
    const ampm = h < 12 ? 'AM' : 'PM';
    const h12 = h % 12 === 0 ? 12 : h % 12;
    hourlyMap.set(h, { hour: h, label: `${h12} ${ampm}` });
  }
  diurnalProfiles
    .filter((r) => r.day_type === dayType)
    .forEach((r) => {
      const row = hourlyMap.get(r.hour_of_day);
      if (row) {
        row[r.season] = r.avg_kw;
      }
    });
  const diurnalChartData = Array.from(hourlyMap.values());

  // Aggregate Tariff Matrix for Stacked Bar (Energy Cost vs Demand Charge)
  const tariffChartData = tariffMatrix.map((r) => ({
    name: `${r.season} ${r.period_type}`,
    energy_cost: r.energy_cost,
    demand_charge: r.demand_charge,
    total_kwh: r.total_kwh,
  }));

  // Season summary cards
  const seasonPeakAvg = ['Summer', 'Winter', 'Shoulder'].map((s) => {
    const rows = diurnalProfiles.filter((r) => r.season === s && r.day_type === dayType);
    const maxAvg = rows.reduce((m, r) => Math.max(m, r.avg_kw), 0);
    const avgTemp =
      rows.length > 0
        ? rows.reduce((a, r) => a + r.avg_outdoor_temp_c, 0) / rows.length
        : 0;
    return { season: s, maxAvg, avgTemp };
  });

  const seasonIcon = {
    Summer: <Sun className="w-4 h-4 text-[#FBC02D]" />,
    Winter: <Snowflake className="w-4 h-4 text-[#38BDF8]" />,
    Shoulder: <Leaf className="w-4 h-4 text-[#7CB342]" />,
  };

  return (
    <div className="space-y-5">
      {/* Header & Day Type Toggle */}
      <div className="telemetry-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[#F4F4F5]">
            Seasonal Load Profiles & Time-of-Use Tariff Structure — {facilityName}
          </h2>
          <p className="text-xs text-[#9CA3AF]">
            24-hour diurnal curves across Summer, Winter, and Shoulder seasons with On-Peak tariff exposure
          </p>
        </div>

        <div className="inline-flex rounded-md bg-[#18181B] p-1 border border-[#333338] text-xs">
          {['Weekday', 'Weekend'].map((dt) => (
            <button
              key={dt}
              onClick={() => setDayType(dt)}
              className={`px-3 py-1.5 rounded font-medium transition-colors ${
                dayType === dt
                  ? 'bg-[#262629] text-[#F4F4F5] border border-[#44444B]'
                  : 'text-[#9CA3AF] hover:text-[#F4F4F5]'
              }`}
            >
              {dt} Profile
            </button>
          ))}
        </div>
      </div>

      {/* Season Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {seasonPeakAvg.map((item) => (
          <div key={item.season} className="telemetry-card p-4 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2 text-xs text-[#9CA3AF]">
                {seasonIcon[item.season]}
                <span className="font-semibold uppercase tracking-wider">{item.season} ({dayType})</span>
              </div>
              <div className="text-2xl font-bold font-mono text-[#F4F4F5] mt-2">
                {item.maxAvg.toLocaleString('en-US', { maximumFractionDigits: 0 })}{' '}
                <span className="text-sm font-normal text-[#9CA3AF]">kW avg peak</span>
              </div>
            </div>
            <div className="text-right">
              <div className="text-[11px] text-[#9CA3AF]">Mean Temp</div>
              <div className="text-base font-mono text-[#D4D4D8]">{item.avgTemp.toFixed(1)} °C</div>
            </div>
          </div>
        ))}
      </div>

      {/* Diurnal Seasonal Comparison Chart */}
      <div className="telemetry-card p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            24-Hour Seasonal Diurnal Load Curve ({dayType}) · Shaded On-Peak Window (12 PM – 8 PM)
          </h3>
          {loading && <span className="text-xs text-[#38BDF8]">Loading...</span>}
        </div>
        <div className="h-[310px]">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={diurnalChartData} margin={{ top: 12, right: 20, left: 6, bottom: 8 }}>
              <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
              <ReferenceArea x1="12 PM" x2="7 PM" fill="#E53935" fillOpacity={0.08} />
              <XAxis dataKey="label" tick={{ fill: '#9CA3AF', fontSize: 11 }} interval={2} />
              <YAxis
                tick={{ fill: '#9CA3AF', fontSize: 11 }}
                tickFormatter={(v) => `${v.toLocaleString()} kW`}
                width={74}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#18181B',
                  borderColor: '#333338',
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line
                type="monotone"
                dataKey="Summer"
                stroke="#FBC02D"
                strokeWidth={2.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="Winter"
                stroke="#38BDF8"
                strokeWidth={2.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="Shoulder"
                stroke="#7CB342"
                strokeWidth={2.2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Tariff Cost Breakdown & Rate Table */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="telemetry-card p-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF] mb-3">
            Energy Cost vs. Demand Charges by Season & Tariff Period
          </h3>
          <div className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tariffChartData} margin={{ top: 10, right: 16, left: 10, bottom: 28 }}>
                <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fill: '#9CA3AF', fontSize: 10 }}
                  angle={-25}
                  textAnchor="end"
                  interval={0}
                />
                <YAxis
                  tick={{ fill: '#9CA3AF', fontSize: 11 }}
                  tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#18181B',
                    borderColor: '#333338',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  formatter={(v) => `$${Number(v).toLocaleString()}`}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="energy_cost" name="Base Energy ($)" stackId="a" fill="#38BDF8" />
                <Bar
                  dataKey="demand_charge"
                  name="Demand Charge ($)"
                  stackId="a"
                  fill="#E53935"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="telemetry-card overflow-hidden">
          <div className="px-5 py-3 border-b border-[#333338]">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
              Utility Time-of-Use Tariff Schedule
            </h3>
          </div>
          <div className="overflow-x-auto max-h-[300px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#18181B] text-[#9CA3AF] border-b border-[#333338]">
                <tr>
                  <th className="py-2.5 px-4">Season</th>
                  <th className="py-2.5 px-4">Period</th>
                  <th className="py-2.5 px-4">Window</th>
                  <th className="py-2.5 px-4 text-right">Energy ($/kWh)</th>
                  <th className="py-2.5 px-4 text-right">Demand ($/kW)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2E2E32]">
                {schedules.map((s) => (
                  <tr key={s.tariff_id} className="hover:bg-[#262629]">
                    <td className="py-2 px-4 text-[#F4F4F5]">{s.season}</td>
                    <td className="py-2 px-4">
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                          s.period_type === 'On-Peak'
                            ? 'bg-[#E53935]/15 text-[#FCA5A5]'
                            : s.period_type === 'Mid-Peak'
                            ? 'bg-[#FBC02D]/15 text-[#FDE047]'
                            : 'bg-[#7CB342]/15 text-[#A3E635]'
                        }`}
                      >
                        {s.period_type}
                      </span>
                    </td>
                    <td className="py-2 px-4 font-mono text-[#9CA3AF]">
                      {String(s.start_hour).padStart(2, '0')}:00 – {String(s.end_hour).padStart(2, '0')}:00
                    </td>
                    <td className="py-2 px-4 text-right font-mono text-[#F4F4F5]">
                      ${Number(s.energy_rate_per_kwh).toFixed(4)}
                    </td>
                    <td className="py-2 px-4 text-right font-mono text-[#D4D4D8]">
                      ${Number(s.demand_charge_per_kw).toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
