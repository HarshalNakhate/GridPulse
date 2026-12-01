import React, { useState } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';
import { ChevronLeft, ChevronRight, Layers, Calendar } from 'lucide-react';

const SUBMETER_LAYERS = [
  { key: 'datacenter_kw', label: 'Data Center / Base', color: '#0E7490' },
  { key: 'machinery_kw', label: 'Industrial Machinery', color: '#0284C7' },
  { key: 'hvac_kw', label: 'HVAC', color: '#2DD4BF' },
  { key: 'lighting_kw', label: 'Lighting & Office', color: '#818CF8' },
  { key: 'ev_kw', label: 'EV Chargers', color: '#F59E0B' },
];

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;

  return (
    <div className="bg-[#18181B]/95 border border-[#333338] rounded-lg p-3 shadow-xl text-xs min-w-[220px]">
      <div className="flex items-center justify-between border-b border-[#333338] pb-1.5 mb-2">
        <span className="font-semibold text-[#F4F4F5]">{pt.label || label}</span>
        {pt.period_type && (
          <span className="px-1.5 py-0.5 rounded bg-[#262629] text-[10px] text-[#9CA3AF]">
            {pt.period_type}
          </span>
        )}
      </div>

      <div className="space-y-1 font-mono">
        {pt.actual_kw !== null && pt.actual_kw !== undefined && (
          <div className="flex justify-between">
            <span className="text-[#38BDF8]">Actual Total:</span>
            <span className="font-bold text-[#F4F4F5]">{pt.actual_kw.toLocaleString()} kW</span>
          </div>
        )}
        {pt.predicted_kw !== null && pt.predicted_kw !== undefined && (
          <div className="flex justify-between">
            <span className="text-[#9CA3AF]">Predicted Load:</span>
            <span className="font-semibold text-[#E5E7EB]">{pt.predicted_kw.toLocaleString()} kW</span>
          </div>
        )}
        <div className="flex justify-between">
          <span className="text-[#E53935]">Peak Threshold:</span>
          <span className="text-[#FCA5A5]">{pt.threshold_kw?.toLocaleString()} kW</span>
        </div>
        {pt.outdoor_temp_c !== null && pt.outdoor_temp_c !== undefined && (
          <div className="flex justify-between text-[#9CA3AF]">
            <span>Outdoor Temp:</span>
            <span>{pt.outdoor_temp_c} °C</span>
          </div>
        )}
      </div>

      {pt.actual_kw !== null && pt.actual_kw !== undefined && (
        <div className="mt-2 pt-2 border-t border-[#333338] space-y-1">
          {SUBMETER_LAYERS.map((layer) => (
            <div key={layer.key} className="flex items-center justify-between text-[11px]">
              <span className="flex items-center gap-1.5 text-[#9CA3AF]">
                <span className="w-2 h-2 rounded-sm" style={{ backgroundColor: layer.color }} />
                {layer.label}
              </span>
              <span className="font-mono text-[#D4D4D8]">
                {(pt[layer.key] ?? 0).toLocaleString()} kW
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function MainLoadChart({
  timeseries,
  timeframe,
  onTimeframeChange,
  onShiftDate,
  customRange,
  onCustomRangeChange,
  loading,
}) {
  const [showSubmeters, setShowSubmeters] = useState(true);

  const points = timeseries?.points || [];
  const thresholdKw = timeseries?.threshold_kw || 5142;
  const displayDate = timeseries?.display_date || 'Dec 01, 2026';

  // Compute clean Y-axis max (6,000 kW for Facility 1, scaled for smaller facilities)
  const maxVal = points.reduce(
    (acc, p) => Math.max(acc, p.actual_kw || 0, p.predicted_kw || 0, thresholdKw),
    0
  );
  const yMax = maxVal <= 6000 && maxVal > 4000 ? 6000 : Math.ceil((maxVal * 1.12) / 500) * 500;

  // Locate current-time cursor label (10:00 AM on Dec 1, 2026)
  const cursorPoint = points.find((p) => p.is_current_cursor);

  const timeframeButtons = [
    { id: 'today', label: 'Today' },
    { id: 'yesterday', label: 'Yesterday' },
    { id: 'last7days', label: 'Last 7 Days' },
    { id: 'custom', label: 'Custom' },
  ];

  // For single-day view show 12 AM, 06 AM, 12 PM, 06 PM ticks
  const singleDayTicks = ['12 AM', '06 AM', '12 PM', '06 PM'];

  return (
    <div className="telemetry-card p-5">
      {/* Control Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md bg-[#18181B] p-1 border border-[#333338]">
            {timeframeButtons.map((btn) => (
              <button
                key={btn.id}
                onClick={() => onTimeframeChange(btn.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded transition-colors ${
                  timeframe === btn.id
                    ? 'bg-[#262629] text-[#F4F4F5] border border-[#44444B] shadow-sm'
                    : 'text-[#9CA3AF] hover:text-[#F4F4F5]'
                }`}
              >
                {btn.label}
              </button>
            ))}
          </div>

          <div className="inline-flex items-center rounded-md bg-[#18181B] border border-[#333338]">
            <button
              onClick={() => onShiftDate(-1)}
              className="p-1.5 text-[#9CA3AF] hover:text-[#F4F4F5] transition-colors"
              title="Previous Day"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="px-2.5 text-xs font-medium text-[#E5E7EB] flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-[#38BDF8]" />
              {displayDate}
            </span>
            <button
              onClick={() => onShiftDate(1)}
              className="p-1.5 text-[#9CA3AF] hover:text-[#F4F4F5] transition-colors"
              title="Next Day"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          {timeframe === 'custom' && (
            <div className="flex items-center gap-2 text-xs">
              <input
                type="date"
                value={customRange.start}
                max={customRange.end}
                onChange={(e) =>
                  onCustomRangeChange({ ...customRange, start: e.target.value })
                }
                className="bg-[#18181B] border border-[#333338] rounded px-2 py-1 text-[#F4F4F5]"
              />
              <span className="text-[#9CA3AF]">to</span>
              <input
                type="date"
                value={customRange.end}
                min={customRange.start}
                max="2026-12-01"
                onChange={(e) =>
                  onCustomRangeChange({ ...customRange, end: e.target.value })
                }
                className="bg-[#18181B] border border-[#333338] rounded px-2 py-1 text-[#F4F4F5]"
              />
            </div>
          )}
        </div>

        {/* Legend & Sub-meter Layer Toggle */}
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <div className="flex items-center gap-3 text-[#9CA3AF]">
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-2 rounded-sm bg-[#38BDF8]/60 border border-[#38BDF8]" />
              Actual Load
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 border-t-2 border-dashed border-[#E5E7EB]" />
              Predicted Trajectory
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-4 border-t-2 border-[#E53935]" />
              Peak Threshold ({thresholdKw.toLocaleString()} kW)
            </span>
          </div>

          <button
            onClick={() => setShowSubmeters((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs transition-colors ${
              showSubmeters
                ? 'bg-[#262629] border-[#38BDF8]/50 text-[#38BDF8]'
                : 'bg-[#18181B] border-[#333338] text-[#9CA3AF]'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            Sub-Meters
          </button>
        </div>
      </div>

      {/* Main Multi-Layer Chart */}
      <div className="h-[360px] w-full relative">
        {loading && (
          <div className="absolute inset-0 bg-[#141414]/40 z-10 flex items-center justify-center text-xs text-[#9CA3AF]">
            Updating telemetry stream...
          </div>
        )}
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={points} margin={{ top: 14, right: 20, left: 6, bottom: 8 }}>
            <defs>
              <linearGradient id="actualLoadGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#38BDF8" stopOpacity={0.38} />
                <stop offset="95%" stopColor="#0F172A" stopOpacity={0.08} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              stroke="#9CA3AF"
              tick={{ fill: '#9CA3AF', fontSize: 11 }}
              tickLine={false}
              axisLine={{ stroke: '#333338' }}
              ticks={
                timeframe === 'today' || timeframe === 'yesterday' ? singleDayTicks : undefined
              }
              minTickGap={36}
            />
            <YAxis
              domain={[0, yMax]}
              stroke="#9CA3AF"
              tick={{ fill: '#9CA3AF', fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v) => `${v.toLocaleString()} kW`}
              width={74}
            />
            <Tooltip content={<CustomTooltip />} />

            {/* Stacked Sub-Meter Layers */}
            {showSubmeters &&
              SUBMETER_LAYERS.map((layer) => (
                <Area
                  key={layer.key}
                  type="monotone"
                  dataKey={layer.key}
                  stackId="submeters"
                  stroke={layer.color}
                  strokeWidth={1}
                  fill={layer.color}
                  fillOpacity={0.28}
                  isAnimationActive={false}
                  connectNulls={false}
                />
              ))}

            {/* Solid Teal-Slate Total Actual Area */}
            <Area
              type="monotone"
              dataKey="actual_kw"
              name="Actual Demand"
              stroke="#38BDF8"
              strokeWidth={2.5}
              fill="url(#actualLoadGrad)"
              isAnimationActive={false}
              connectNulls={false}
            />

            {/* Dashed Gray/White 24h Predicted Load Trajectory */}
            <Line
              type="monotone"
              dataKey="predicted_kw"
              name="Predicted Load"
              stroke="#E5E7EB"
              strokeWidth={2}
              strokeDasharray="6 4"
              dot={false}
              isAnimationActive={false}
            />

            {/* Vertical Dotted Current-Time Cursor */}
            {cursorPoint && (
              <ReferenceLine
                x={cursorPoint.label}
                stroke="#9CA3AF"
                strokeDasharray="3 3"
                strokeWidth={1.5}
                label={{
                  value: '10:00 AM',
                  position: 'top',
                  fill: '#D4D4D8',
                  fontSize: 10,
                }}
              />
            )}

            {/* Horizontal Crimson Peak Demand Threshold Line */}
            <ReferenceLine
              y={thresholdKw}
              stroke="#E53935"
              strokeWidth={1.8}
              label={{
                value: `Peak Threshold ${thresholdKw.toLocaleString()} kW`,
                position: 'insideTopRight',
                fill: '#FCA5A5',
                fontSize: 11,
              }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Sub-meter compact legend strip */}
      {showSubmeters && (
        <div className="mt-3 pt-3 border-t border-[#333338] flex flex-wrap items-center justify-between gap-2 text-xs text-[#9CA3AF]">
          <span className="font-medium text-[#D4D4D8]">Sub-Meter Load Layers:</span>
          <div className="flex flex-wrap items-center gap-4">
            {SUBMETER_LAYERS.map((layer) => (
              <span key={layer.key} className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: layer.color }} />
                {layer.label}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
