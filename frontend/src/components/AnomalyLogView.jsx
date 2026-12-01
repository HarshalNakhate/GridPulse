import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
} from 'recharts';
import { AlertTriangle, DollarSign, ShieldAlert, Cpu } from 'lucide-react';
import { api } from '../api/client';

const TYPE_COLORS = {
  'Peak Surge': '#E53935',
  'Off-Hours Phantom Load': '#FBC02D',
  'Seasonal Drift': '#38BDF8',
  'Sensor Drop': '#A855F7',
};

const TYPE_BADGE = {
  'Peak Surge': 'bg-[#E53935]/15 text-[#FCA5A5] border-[#E53935]/40',
  'Off-Hours Phantom Load': 'bg-[#FBC02D]/15 text-[#FDE047] border-[#FBC02D]/40',
  'Seasonal Drift': 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/40',
  'Sensor Drop': 'bg-purple-500/15 text-purple-300 border-purple-500/40',
};

export default function AnomalyLogView({ facilities }) {
  const [facilityFilter, setFacilityFilter] = useState(0);
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [subsystemFilter, setSubsystemFilter] = useState('ALL');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .getAnomalies({
        facilityId: facilityFilter,
        anomalyType: typeFilter,
        subsystem: subsystemFilter,
        limit: 150,
      })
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
  }, [facilityFilter, typeFilter, subsystemFilter]);

  const byType = data?.by_type || [];
  const bySub = data?.by_subsystem || [];
  const events = data?.events || [];

  const totalEvents = byType.reduce((acc, r) => acc + r.event_count, 0);
  const totalWaste = byType.reduce((acc, r) => acc + (r.total_waste_usd || 0), 0);
  const peakSurges = byType.find((r) => r.anomaly_type === 'Peak Surge')?.event_count || 0;
  const phantomLoads =
    byType.find((r) => r.anomaly_type === 'Off-Hours Phantom Load')?.event_count || 0;

  return (
    <div className="space-y-5">
      {/* Filter Bar */}
      <div className="telemetry-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-[#F4F4F5]">
            Hybrid Anomaly Detection Audit (Isolation Forest + Modified Z-Score MAD)
          </h2>
          <p className="text-xs text-[#9CA3AF]">
            Flags Peak Surges, Off-Hours Phantom Loads, Seasonal Drift, and Meter Sensor Dropouts
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <select
            value={facilityFilter}
            onChange={(e) => setFacilityFilter(Number(e.target.value))}
            className="bg-[#18181B] border border-[#333338] rounded px-3 py-1.5 text-[#F4F4F5]"
          >
            <option value={0}>All Facilities</option>
            {facilities.map((f) => (
              <option key={f.facility_id} value={f.facility_id}>
                {f.facility_name}
              </option>
            ))}
          </select>

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="bg-[#18181B] border border-[#333338] rounded px-3 py-1.5 text-[#F4F4F5]"
          >
            <option value="ALL">All Anomaly Types</option>
            <option value="Peak Surge">Peak Surge</option>
            <option value="Off-Hours Phantom Load">Off-Hours Phantom Load</option>
            <option value="Seasonal Drift">Seasonal Drift</option>
            <option value="Sensor Drop">Sensor Drop</option>
          </select>

          <select
            value={subsystemFilter}
            onChange={(e) => setSubsystemFilter(e.target.value)}
            className="bg-[#18181B] border border-[#333338] rounded px-3 py-1.5 text-[#F4F4F5]"
          >
            <option value="ALL">All Subsystems</option>
            <option value="HVAC">HVAC</option>
            <option value="Industrial Machinery">Industrial Machinery</option>
            <option value="Lighting & Office">Lighting & Office</option>
            <option value="Data Center / Base">Data Center / Base</option>
            <option value="EV Chargers">EV Chargers</option>
          </select>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Flagged Anomalies</span>
            <ShieldAlert className="w-4 h-4 text-[#38BDF8]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F4F4F5] mt-2">
            {totalEvents.toLocaleString()}
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">Across selected scope</div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Estimated Waste Impact</span>
            <DollarSign className="w-4 h-4 text-[#E53935]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#FCA5A5] mt-2">
            ${totalWaste.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">Energy + Demand Penalty</div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Peak Surge Events</span>
            <AlertTriangle className="w-4 h-4 text-[#E53935]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#F4F4F5] mt-2">
            {peakSurges.toLocaleString()}
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">09:00–20:00 High-Tariff Spikes</div>
        </div>

        <div className="telemetry-card p-4">
          <div className="flex items-center justify-between text-xs text-[#9CA3AF]">
            <span>Off-Hours Phantom Loads</span>
            <Cpu className="w-4 h-4 text-[#FBC02D]" />
          </div>
          <div className="text-2xl font-bold font-mono text-[#FDE047] mt-2">
            {phantomLoads.toLocaleString()}
          </div>
          <div className="text-[11px] text-[#9CA3AF] mt-1">22:00–05:00 Unscheduled Draw</div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="telemetry-card p-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF] mb-3">
            Estimated Waste ($) by Anomaly Type
          </h3>
          <div className="h-[230px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={byType} margin={{ top: 8, right: 16, left: 6, bottom: 8 }}>
                <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="anomaly_type" tick={{ fill: '#9CA3AF', fontSize: 11 }} />
                <YAxis
                  tick={{ fill: '#9CA3AF', fontSize: 11 }}
                  tickFormatter={(v) => `$${v.toLocaleString()}`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#18181B',
                    borderColor: '#333338',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  formatter={(v) => [`$${Number(v).toLocaleString()}`, 'Waste Cost']}
                />
                <Bar dataKey="total_waste_usd" radius={[4, 4, 0, 0]}>
                  {byType.map((entry) => (
                    <Cell
                      key={entry.anomaly_type}
                      fill={TYPE_COLORS[entry.anomaly_type] || '#38BDF8'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="telemetry-card p-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF] mb-3">
            Anomalies by Subsystem
          </h3>
          <div className="h-[230px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bySub} layout="vertical" margin={{ top: 8, right: 20, left: 30, bottom: 8 }}>
                <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#9CA3AF', fontSize: 11 }} />
                <YAxis
                  dataKey="subsystem"
                  type="category"
                  width={130}
                  tick={{ fill: '#D4D4D8', fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#18181B',
                    borderColor: '#333338',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="event_count" name="Events" fill="#2DD4BF" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Detailed Audit Table */}
      <div className="telemetry-card overflow-hidden">
        <div className="px-5 py-3 border-b border-[#333338] flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Recent Flagged Telemetry Events (Showing {events.length})
          </h3>
          {loading && <span className="text-xs text-[#38BDF8]">Loading...</span>}
        </div>
        <div className="overflow-x-auto max-h-[420px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#18181B] text-[#9CA3AF] sticky top-0 border-b border-[#333338]">
              <tr>
                <th className="py-2.5 px-4">Timestamp</th>
                <th className="py-2.5 px-4">Facility</th>
                <th className="py-2.5 px-4">Meter / Subsystem</th>
                <th className="py-2.5 px-4 text-right">Expected</th>
                <th className="py-2.5 px-4 text-right">Actual</th>
                <th className="py-2.5 px-4 text-right">Deviation</th>
                <th className="py-2.5 px-4">Classification</th>
                <th className="py-2.5 px-4 text-right">Est. Waste</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2E2E32]">
              {events.map((ev) => (
                <tr key={ev.log_id} className="hover:bg-[#262629] transition-colors">
                  <td className="py-2.5 px-4 font-mono text-[#D4D4D8] whitespace-nowrap">
                    {ev.timestamp}
                  </td>
                  <td className="py-2.5 px-4 text-[#F4F4F5]">{ev.facility_name}</td>
                  <td className="py-2.5 px-4">
                    <div className="text-[#F4F4F5] font-medium">{ev.subsystem}</div>
                    <div className="text-[10px] font-mono text-[#9CA3AF]">{ev.meter_code}</div>
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono text-[#9CA3AF]">
                    {ev.predicted_kw.toLocaleString()} kW
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono font-semibold text-[#F4F4F5]">
                    {ev.actual_kw.toLocaleString()} kW
                  </td>
                  <td
                    className={`py-2.5 px-4 text-right font-mono font-semibold ${
                      ev.deviation_pct > 0 ? 'text-[#FCA5A5]' : 'text-purple-300'
                    }`}
                  >
                    {ev.deviation_pct > 0 ? '+' : ''}
                    {ev.deviation_pct}%
                  </td>
                  <td className="py-2.5 px-4">
                    <span
                      className={`px-2 py-0.5 rounded border text-[11px] font-medium whitespace-nowrap ${
                        TYPE_BADGE[ev.anomaly_type] || 'bg-[#262629] text-[#D4D4D8]'
                      }`}
                    >
                      {ev.anomaly_type}
                    </span>
                  </td>
                  <td className="py-2.5 px-4 text-right font-mono font-semibold text-[#F4F4F5]">
                    ${ev.estimated_excess_cost.toFixed(2)}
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
