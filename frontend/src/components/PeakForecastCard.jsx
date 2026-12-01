import React from 'react';
import { Zap } from 'lucide-react';

export default function PeakForecastCard({ data }) {
  if (!data) return null;

  const {
    current_peak_kw = 0,
    peak_subtitle = '',
    forecast_5day = [],
  } = data;

  const badgeStyles = {
    breach: 'bg-[#E53935] text-white ring-2 ring-[#E53935]/30',
    warning: 'bg-[#FBC02D] text-[#141414] ring-2 ring-[#FBC02D]/30',
    safe: 'bg-[#7CB342] text-[#141414] ring-2 ring-[#7CB342]/25',
  };

  return (
    <div className="telemetry-card p-5 flex flex-col justify-between">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Zap className="w-4 h-4 text-[#E53935]" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Peak Demand Forecast
          </h3>
        </div>
        <span className="text-[11px] text-[#9CA3AF]">5-Day Horizon</span>
      </div>

      {/* Central Hero Readout */}
      <div className="mt-3 flex flex-col items-center text-center">
        <div className="text-3xl font-bold tracking-tight text-[#F4F4F5] font-mono">
          {current_peak_kw.toLocaleString('en-US')}{' '}
          <span className="text-base font-medium text-[#9CA3AF]">kW</span>
        </div>
        <div className="text-xs text-[#9CA3AF] mt-0.5">
          Peak Threshold · <span className="text-[#D4D4D8]">{peak_subtitle}</span>
        </div>
      </div>

      {/* 5-Day Mini Forecast Strip */}
      <div className="mt-4 grid grid-cols-5 gap-2 pt-3 border-t border-[#333338]">
        {forecast_5day.map((day, idx) => (
          <div
            key={day.date}
            className={`flex flex-col items-center p-2 rounded-md ${
              idx === 0 ? 'bg-[#262629] border border-[#333338]' : 'bg-transparent'
            }`}
          >
            <span className="text-[11px] font-medium text-[#9CA3AF]">{day.day_label}</span>
            <div
              className={`my-1.5 w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold ${
                badgeStyles[day.status] || badgeStyles.safe
              }`}
              title={
                day.status === 'breach'
                  ? 'Critical Peak Limit Breach'
                  : day.status === 'warning'
                  ? 'Target Threshold Exceeded'
                  : 'Within Optimal Threshold'
              }
            >
              P
            </div>
            <span className="text-[11px] font-mono font-semibold text-[#F4F4F5]">
              {day.predicted_peak_kw.toLocaleString('en-US')}
            </span>
            <span className="text-[9px] text-[#9CA3AF]">kW</span>
          </div>
        ))}
      </div>
    </div>
  );
}
