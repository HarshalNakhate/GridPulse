import React from 'react';
import { Activity } from 'lucide-react';

export default function CurrentDemandCard({ data }) {
  if (!data) return null;

  const {
    current_kw = 0,
    predicted_kw = 0,
    status = 'Optimal',
    gauge_max_kw = 6000,
    segments = [],
  } = data;

  const pct = (val) => Math.min(100, Math.max(0, (val / gauge_max_kw) * 100));
  const currentPct = pct(current_kw);
  const predictedPct = pct(predicted_kw);

  const statusColors = {
    Optimal: 'bg-[#7CB342]/15 text-[#7CB342] border-[#7CB342]/40',
    Caution: 'bg-[#FBC02D]/15 text-[#FBC02D] border-[#FBC02D]/40',
    Breach: 'bg-[#E53935]/15 text-[#E53935] border-[#E53935]/40',
  };

  const deltaKw = current_kw - predicted_kw;
  const deltaSign = deltaKw >= 0 ? '+' : '';

  return (
    <div className="telemetry-card p-5 flex flex-col justify-between">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-[#38BDF8]" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Current Demand
          </h3>
        </div>
        <span
          className={`px-2 py-0.5 text-[11px] font-medium rounded border ${
            statusColors[status] || statusColors.Optimal
          }`}
        >
          {status}
        </span>
      </div>

      {/* Hero Readout */}
      <div className="mt-3 flex items-baseline justify-between">
        <div>
          <div className="text-3xl font-bold tracking-tight text-[#F4F4F5] font-mono">
            {current_kw.toLocaleString('en-US', { maximumFractionDigits: 0 })}{' '}
            <span className="text-base font-medium text-[#9CA3AF]">kW</span>
          </div>
          <div className="text-xs text-[#9CA3AF] mt-1">
            Variance vs forecast:{' '}
            <span className={deltaKw > 0 ? 'text-[#FBC02D]' : 'text-[#2DD4BF]'}>
              {deltaSign}
              {deltaKw.toFixed(1)} kW
            </span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-[11px] uppercase tracking-wider text-[#9CA3AF]">Predicted</div>
          <div className="text-lg font-semibold text-[#E5E7EB] font-mono">
            {predicted_kw.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}{' '}
            <span className="text-xs text-[#9CA3AF]">kW</span>
          </div>
        </div>
      </div>

      {/* Segmented Threshold Gauge with Top/Bottom Triangle Markers */}
      <div className="mt-5 pt-4 pb-5 relative select-none">
        {/* Top Triangle Marker: Current kW */}
        <div
          className="absolute top-0 -translate-x-1/2 flex flex-col items-center transition-all duration-300"
          style={{ left: `${currentPct}%` }}
        >
          <span className="text-[10px] font-mono font-semibold text-[#38BDF8] whitespace-nowrap mb-0.5">
            Now
          </span>
          <svg width="10" height="7" viewBox="0 0 10 7" className="fill-[#38BDF8]">
            <polygon points="0,0 10,0 5,7" />
          </svg>
        </div>

        {/* Horizontal Segmented Bar */}
        <div className="h-3.5 w-full rounded-sm overflow-hidden flex bg-[#18181B] border border-[#333338]">
          {segments.map((seg, i) => {
            const widthPct = ((seg.to - seg.from) / gauge_max_kw) * 100;
            return (
              <div
                key={seg.label}
                style={{
                  width: `${widthPct}%`,
                  backgroundColor: seg.color,
                }}
                className={`h-full ${i < segments.length - 1 ? 'border-r border-[#141414]' : ''}`}
                title={`${seg.label}: ${seg.from.toLocaleString()} – ${seg.to.toLocaleString()} kW`}
              />
            );
          })}
        </div>

        {/* Bottom Triangle Marker: Predicted kW */}
        <div
          className="absolute bottom-0 -translate-x-1/2 flex flex-col items-center transition-all duration-300"
          style={{ left: `${predictedPct}%` }}
        >
          <svg width="10" height="7" viewBox="0 0 10 7" className="fill-[#F4F4F5]">
            <polygon points="5,0 10,7 0,7" />
          </svg>
          <span className="text-[10px] font-mono text-[#9CA3AF] whitespace-nowrap mt-0.5">
            Pred
          </span>
        </div>
      </div>

      {/* Scale Tick Labels */}
      <div className="flex justify-between text-[11px] font-mono text-[#9CA3AF] mt-1">
        <span>0</span>
        {segments.map((seg) => (
          <span key={seg.label}>{seg.to.toLocaleString('en-US')}</span>
        ))}
      </div>
    </div>
  );
}
