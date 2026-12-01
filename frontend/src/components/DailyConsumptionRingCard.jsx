import React from 'react';
import { Clock } from 'lucide-react';

export default function DailyConsumptionRingCard({ data }) {
  if (!data) return null;

  const {
    current_time_label = '10:00 AM',
    current_kwh = 0,
    current_pct = 0,
    predicted_elapsed_kwh = 0,
    predicted_elapsed_pct = 0,
    predicted_full_day_kwh = 0,
  } = data;

  // Dual-ring SVG parameters
  const size = 124;
  const center = size / 2;
  const rOuter = 50;
  const rInner = 39;
  const cOuter = 2 * Math.PI * rOuter;
  const cInner = 2 * Math.PI * rInner;

  const outerOffset = cOuter - (Math.min(100, current_pct) / 100) * cOuter;
  const innerOffset = cInner - (Math.min(100, predicted_elapsed_pct) / 100) * cInner;

  return (
    <div className="telemetry-card p-5 flex flex-col justify-between">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Clock className="w-4 h-4 text-[#2DD4BF]" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            % Daily Forecast Consumption
          </h3>
        </div>
        <span className="text-[11px] font-mono text-[#9CA3AF]">
          24h Target: {predicted_full_day_kwh.toLocaleString('en-US', { maximumFractionDigits: 0 })} kWh
        </span>
      </div>

      <div className="mt-3 flex items-center justify-between gap-4">
        {/* Radial Progress Ring */}
        <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
          <svg width={size} height={size} className="-rotate-90">
            {/* Outer Track */}
            <circle
              cx={center}
              cy={center}
              r={rOuter}
              fill="transparent"
              stroke="#2E2E32"
              strokeWidth="8"
            />
            {/* Outer Actual Progress */}
            <circle
              cx={center}
              cy={center}
              r={rOuter}
              fill="transparent"
              stroke="#38BDF8"
              strokeWidth="8"
              strokeLinecap="round"
              strokeDasharray={cOuter}
              strokeDashoffset={outerOffset}
              className="transition-all duration-500"
            />
            {/* Inner Track */}
            <circle
              cx={center}
              cy={center}
              r={rInner}
              fill="transparent"
              stroke="#2A2A2E"
              strokeWidth="5"
            />
            {/* Inner Predicted Progress */}
            <circle
              cx={center}
              cy={center}
              r={rInner}
              fill="transparent"
              stroke="#9CA3AF"
              strokeWidth="5"
              strokeDasharray={cInner}
              strokeDashoffset={innerOffset}
              strokeLinecap="round"
              className="transition-all duration-500"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-xs font-mono font-bold text-[#F4F4F5]">{current_time_label}</span>
            <span className="text-[10px] text-[#9CA3AF]">Elapsed</span>
          </div>
        </div>

        {/* Metrics Breakdown */}
        <div className="flex-1 space-y-3">
          <div className="p-2.5 rounded-md bg-[#262629] border border-[#333338]">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs text-[#9CA3AF]">
                <span className="w-2 h-2 rounded-full bg-[#38BDF8]" />
                Current
              </span>
              <span className="text-sm font-bold font-mono text-[#F4F4F5]">{current_pct}%</span>
            </div>
            <div className="text-xs font-mono text-[#D4D4D8] mt-0.5 text-right">
              {current_kwh.toLocaleString('en-US', { maximumFractionDigits: 0 })} kWh
            </div>
          </div>

          <div className="p-2.5 rounded-md bg-[#262629] border border-[#333338]">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs text-[#9CA3AF]">
                <span className="w-2 h-2 rounded-full bg-[#9CA3AF]" />
                Predicted
              </span>
              <span className="text-sm font-bold font-mono text-[#E5E7EB]">
                {predicted_elapsed_pct}%
              </span>
            </div>
            <div className="text-xs font-mono text-[#9CA3AF] mt-0.5 text-right">
              {predicted_elapsed_kwh.toLocaleString('en-US', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })}{' '}
              kWh
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
