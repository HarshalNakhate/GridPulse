import React, { useEffect, useState } from 'react';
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
import {
  Pause,
  Play,
  RotateCcw,
  Sliders,
  Zap,
  ShieldAlert,
  DollarSign,
  Cpu,
  Thermometer,
  Wind,
  Cog,
} from 'lucide-react';
import { api } from '../api/client';

function LiveTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0]?.payload;
  if (!pt) return null;

  return (
    <div className="bg-[#18181B]/95 border border-[#333338] rounded-lg p-3 shadow-xl text-xs min-w-[240px]">
      <div className="flex items-center justify-between border-b border-[#333338] pb-1.5 mb-2">
        <span className="font-semibold text-[#F4F4F5]">{pt.label}</span>
        <span className="font-mono text-[10px] text-[#9CA3AF]">
          Temp: {pt.outdoor_temp_sim_c}°C
        </span>
      </div>
      <div className="space-y-1 font-mono">
        {pt.actual_kw !== null && pt.actual_kw !== undefined && (
          <div className="flex justify-between">
            <span className="text-[#2DD4BF]">Actual Elapsed:</span>
            <span className="font-bold text-[#F4F4F5]">{pt.actual_kw.toLocaleString()} kW</span>
          </div>
        )}
        <div className="flex justify-between">
          <span className="text-[#F59E0B]">Live Simulated:</span>
          <span className="font-bold text-[#FDE047]">{pt.simulated_kw.toLocaleString()} kW</span>
        </div>
        <div className="flex justify-between">
          <span className="text-[#9CA3AF]">Baseline Model:</span>
          <span className="text-[#E5E7EB]">{pt.predicted_kw.toLocaleString()} kW</span>
        </div>
        <div className="flex justify-between text-[11px] text-[#9CA3AF]">
          <span>95% Conf. Band:</span>
          <span>
            {pt.confidence_lower_kw.toLocaleString()} – {pt.confidence_upper_kw.toLocaleString()} kW
          </span>
        </div>
        <div className="flex justify-between text-[11px] pt-1 border-t border-[#333338]">
          <span className="text-[#9CA3AF]">IsoForest Risk:</span>
          <span
            className={
              pt.anomaly_risk_score > 75
                ? 'text-[#EF4444] font-semibold'
                : pt.anomaly_risk_score > 45
                ? 'text-[#F59E0B]'
                : 'text-[#2DD4BF]'
            }
          >
            {pt.anomaly_risk_score.toFixed(1)} / 100
          </span>
        </div>
      </div>
    </div>
  );
}

export default function LivePredictionsView({ facilityId, facilityName }) {
  const [tempOffsetC, setTempOffsetC] = useState(0);
  const [hvacLoadPct, setHvacLoadPct] = useState(0);
  const [machineryShiftPct, setMachineryShiftPct] = useState(0);
  const [isStreaming, setIsStreaming] = useState(true);
  const [tick, setTick] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  // Auto-refresh interval every 3 seconds when streaming is active
  useEffect(() => {
    if (!isStreaming) return undefined;
    const id = setInterval(() => {
      setTick((t) => t + 1);
    }, 3000);
    return () => clearInterval(id);
  }, [isStreaming]);

  useEffect(() => {
    let active = true;
    api
      .getLivePredictions({
        facilityId,
        tempOffsetC,
        hvacLoadPct,
        machineryShiftPct,
        tick,
      })
      .then((res) => {
        if (active) {
          setData(res);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, [facilityId, tempOffsetC, hvacLoadPct, machineryShiftPct, tick]);

  const handleReset = () => {
    setTempOffsetC(0);
    setHvacLoadPct(0);
    setMachineryShiftPct(0);
  };

  const isModified = tempOffsetC !== 0 || hvacLoadPct !== 0 || machineryShiftPct !== 0;

  const trajectory = (data?.hourly_trajectory || []).map((pt) => ({
    ...pt,
    conf_base: pt.confidence_lower_kw,
    conf_band: Math.max(0, Number((pt.confidence_upper_kw - pt.confidence_lower_kw).toFixed(1))),
  }));

  const currentKw = data?.current_kw ?? 0;
  const next15mKw = data?.predicted_next_15m_kw ?? 0;
  const ciKw = data?.confidence_interval_kw ?? 0;
  const delta15m = next15mKw - currentKw;

  const breachProb = data?.breach_probability_pct ?? 0;
  const peakTodayKw = data?.predicted_peak_today_kw ?? 0;
  const threshKw = data?.target_threshold_kw ?? 5142;
  const peakTime = data?.projected_peak_time ?? '02:00 PM';
  const chargeImpact = data?.estimated_demand_charge_impact ?? 0;
  const demandRate = data?.demand_charge_rate_per_kw ?? 16.75;

  const riskBadge =
    breachProb >= 75
      ? { label: 'HIGH BREACH RISK', cls: 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/40', accent: 'text-[#EF4444]' }
      : breachProb >= 40
      ? { label: 'MODERATE RISK', cls: 'bg-[#F59E0B]/15 text-[#FDE047] border-[#F59E0B]/40', accent: 'text-[#F59E0B]' }
      : { label: 'SAFE ENVELOPE', cls: 'bg-[#2DD4BF]/15 text-[#2DD4BF] border-[#2DD4BF]/40', accent: 'text-[#2DD4BF]' };

  const maxChartVal = trajectory.reduce(
    (acc, p) => Math.max(acc, p.confidence_upper_kw || 0, p.actual_kw || 0, threshKw),
    0
  );
  const yMax =
    maxChartVal <= 6500 && maxChartVal > 4000
      ? Math.max(6000, Math.ceil((maxChartVal * 1.06) / 500) * 500)
      : Math.ceil((maxChartVal * 1.1) / 500) * 500;

  const cursorPoint = trajectory.find((p) => p.is_current_cursor);
  const singleDayTicks = ['12 AM', '06 AM', '12 PM', '06 PM'];
  const subsystems = data?.subsystems_forecast || [];

  return (
    <div className="space-y-5">
      {/* Live Stream Telemetry Banner */}
      <div className="telemetry-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-[#18181B] border border-[#333338] flex items-center justify-center">
            <Cpu className="w-5 h-5 text-[#2DD4BF]" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-sm font-semibold text-[#F4F4F5]">
                Live ML Predictions &amp; What-If Demand Simulator — {facilityName}
              </h2>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[10px] font-semibold tracking-wide ${
                  isStreaming
                    ? 'bg-[#2DD4BF]/15 border-[#2DD4BF]/40 text-[#2DD4BF]'
                    : 'bg-[#333338]/60 border-[#4B4B53] text-[#9CA3AF]'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isStreaming ? 'bg-[#2DD4BF] animate-ping' : 'bg-[#9CA3AF]'
                  }`}
                />
                {isStreaming ? 'LIVE ML STREAM' : 'STREAM PAUSED'}
              </span>
            </div>
            <p className="text-xs text-[#9CA3AF] mt-0.5">
              Seasonal Decomposition + Ridge CDH/HDH Regression + Isolation Forest · SCADA Clock:{' '}
              <span className="font-mono text-[#D4D4D8]">{data?.live_timestamp || '2026-12-01 10:00:00'}</span>
            </p>
          </div>
        </div>

        <button
          onClick={() => setIsStreaming((s) => !s)}
          className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-md border text-xs font-medium transition-colors ${
            isStreaming
              ? 'bg-[#18181B] border-[#2DD4BF]/40 text-[#2DD4BF] hover:bg-[#262629]'
              : 'bg-[#2DD4BF] border-[#2DD4BF] text-[#141414] hover:bg-[#2DD4BF]/90'
          }`}
        >
          {isStreaming ? (
            <>
              <Pause className="w-3.5 h-3.5" />
              Pause Live Stream
            </>
          ) : (
            <>
              <Play className="w-3.5 h-3.5" />
              Resume Live Stream
            </>
          )}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-[#EF4444]/15 border border-[#EF4444]/40 text-xs text-[#FCA5A5]">
          Live prediction error: {error}
        </div>
      )}

      {/* Top Live Prediction KPI Strip */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* KPI 1: Next 15-Min Predicted Load */}
        <div className="telemetry-card p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
              <Zap className="w-4 h-4 text-[#2DD4BF]" />
              Next 15-Min Predicted Load
            </span>
            <span className="text-[11px] font-mono text-[#9CA3AF]">95% CI: ±{ciKw.toFixed(1)} kW</span>
          </div>
          <div className="mt-3 flex items-baseline justify-between">
            <div className="text-3xl font-bold font-mono text-[#F4F4F5]">
              {next15mKw.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}{' '}
              <span className="text-base font-medium text-[#9CA3AF]">kW</span>
            </div>
            <div className="text-right">
              <div className="text-[11px] text-[#9CA3AF]">vs. Current ({currentKw.toLocaleString()} kW)</div>
              <div
                className={`text-sm font-mono font-semibold ${
                  delta15m > 0 ? 'text-[#F59E0B]' : 'text-[#2DD4BF]'
                }`}
              >
                {delta15m >= 0 ? '+' : ''}
                {delta15m.toFixed(1)} kW
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2.5 border-t border-[#333338] flex justify-between text-[11px] text-[#9CA3AF] font-mono">
            <span>Lower Bound: {(next15mKw - ciKw).toFixed(1)} kW</span>
            <span>Upper Bound: {(next15mKw + ciKw).toFixed(1)} kW</span>
          </div>
        </div>

        {/* KPI 2: Peak Threshold Breach Probability */}
        <div className="telemetry-card p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
              <ShieldAlert className="w-4 h-4 text-[#F59E0B]" />
              Peak Threshold Breach Probability
            </span>
            <span className={`px-2 py-0.5 rounded border text-[10px] font-semibold ${riskBadge.cls}`}>
              {riskBadge.label}
            </span>
          </div>
          <div className="mt-3 flex items-baseline justify-between">
            <div className={`text-3xl font-bold font-mono ${riskBadge.accent}`}>
              {breachProb.toFixed(1)}%
            </div>
            <div className="text-right">
              <div className="text-[11px] text-[#9CA3AF]">Projected Peak @ {peakTime}</div>
              <div className="text-sm font-mono font-semibold text-[#F4F4F5]">
                {peakTodayKw.toLocaleString('en-US', { maximumFractionDigits: 1 })} kW
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2.5 border-t border-[#333338] flex justify-between text-[11px] text-[#9CA3AF] font-mono">
            <span>Target Limit: {threshKw.toLocaleString()} kW</span>
            <span className={peakTodayKw > threshKw ? 'text-[#EF4444]' : 'text-[#2DD4BF]'}>
              {peakTodayKw > threshKw
                ? `+${(peakTodayKw - threshKw).toFixed(1)} kW over`
                : `${(threshKw - peakTodayKw).toFixed(1)} kW headroom`}
            </span>
          </div>
        </div>

        {/* KPI 3: Projected Monthly Demand Charge Exposure */}
        <div className="telemetry-card p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
              <DollarSign className="w-4 h-4 text-[#EF4444]" />
              Projected Demand Charge Exposure
            </span>
            <span className="text-[11px] font-mono text-[#9CA3AF]">${demandRate.toFixed(2)} / kW</span>
          </div>
          <div className="mt-3 flex items-baseline justify-between">
            <div
              className={`text-3xl font-bold font-mono ${
                chargeImpact > 0 ? 'text-[#FCA5A5]' : 'text-[#2DD4BF]'
              }`}
            >
              ${chargeImpact.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </div>
            <div className="text-right">
              <div className="text-[11px] text-[#9CA3AF]">Excess Over Target</div>
              <div className="text-sm font-mono font-semibold text-[#F4F4F5]">
                {Math.max(0, peakTodayKw - threshKw).toFixed(1)} kW
              </div>
            </div>
          </div>
          <div className="mt-3 pt-2.5 border-t border-[#333338] flex justify-between text-[11px] text-[#9CA3AF]">
            <span>Tariff Season: Winter</span>
            <span>{chargeImpact > 0 ? 'Demand ratchet triggered' : 'Within contracted budget'}</span>
          </div>
        </div>
      </div>

      {/* Interactive "What-If" Controls + Live Forecast Trajectory Chart */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* What-If Simulator Controls */}
        <div className="xl:col-span-4 telemetry-card p-5 flex flex-col justify-between space-y-5">
          <div className="flex items-center justify-between border-b border-[#333338] pb-3">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#F59E0B]" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#F4F4F5]">
                What-If Live Scenario Simulator
              </h3>
            </div>
            <button
              onClick={handleReset}
              disabled={!isModified}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded border text-[11px] font-medium transition-colors ${
                isModified
                  ? 'bg-[#262629] border-[#F59E0B]/50 text-[#F59E0B] hover:bg-[#333338]'
                  : 'bg-[#18181B] border-[#333338] text-[#6B7280] cursor-not-allowed'
              }`}
            >
              <RotateCcw className="w-3 h-3" />
              Reset to Baseline
            </button>
          </div>

          <div className="space-y-5 flex-1">
            {/* Slider 1: Outdoor Temperature Offset */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="flex items-center gap-1.5 text-[#D4D4D8] font-medium">
                  <Thermometer className="w-3.5 h-3.5 text-[#F59E0B]" />
                  Outdoor Temperature Offset
                </span>
                <span className="font-mono font-semibold text-[#2DD4BF]">
                  {tempOffsetC > 0 ? '+' : ''}
                  {tempOffsetC.toFixed(1)} °C
                </span>
              </div>
              <input
                type="range"
                min={-5}
                max={10}
                step={0.5}
                value={tempOffsetC}
                onChange={(e) => setTempOffsetC(Number(e.target.value))}
                className="w-full accent-[#2DD4BF] cursor-pointer"
              />
              <div className="flex justify-between text-[10px] font-mono text-[#9CA3AF] mt-0.5">
                <span>-5°C (Cold Snap)</span>
                <span>0°C</span>
                <span>+10°C (Heat Spike)</span>
              </div>
            </div>

            {/* Slider 2: HVAC Load Adjustment */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="flex items-center gap-1.5 text-[#D4D4D8] font-medium">
                  <Wind className="w-3.5 h-3.5 text-[#2DD4BF]" />
                  HVAC Load Adjustment
                </span>
                <span className="font-mono font-semibold text-[#F59E0B]">
                  {hvacLoadPct > 0 ? '+' : ''}
                  {hvacLoadPct}%
                </span>
              </div>
              <input
                type="range"
                min={-30}
                max={40}
                step={1}
                value={hvacLoadPct}
                onChange={(e) => setHvacLoadPct(Number(e.target.value))}
                className="w-full accent-[#F59E0B] cursor-pointer"
              />
              <div className="flex justify-between text-[10px] font-mono text-[#9CA3AF] mt-0.5">
                <span>-30% Shed</span>
                <span>0%</span>
                <span>+40% Surge</span>
              </div>
            </div>

            {/* Slider 3: Machinery Shift Load */}
            <div>
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="flex items-center gap-1.5 text-[#D4D4D8] font-medium">
                  <Cog className="w-3.5 h-3.5 text-[#38BDF8]" />
                  Machinery Shift Load
                </span>
                <span className="font-mono font-semibold text-[#F59E0B]">
                  {machineryShiftPct > 0 ? '+' : ''}
                  {machineryShiftPct}%
                </span>
              </div>
              <input
                type="range"
                min={-25}
                max={35}
                step={1}
                value={machineryShiftPct}
                onChange={(e) => setMachineryShiftPct(Number(e.target.value))}
                className="w-full accent-[#38BDF8] cursor-pointer"
              />
              <div className="flex justify-between text-[10px] font-mono text-[#9CA3AF] mt-0.5">
                <span>-25% Defer</span>
                <span>0%</span>
                <span>+35% Ramp</span>
              </div>
            </div>
          </div>

          <div className="p-3 rounded-md bg-[#18181B] border border-[#333338] text-[11px] text-[#9CA3AF]">
            Adjusting sliders invokes real-time Ridge CDH/HDH regression &amp; Isolation Forest risk
            scoring across all 5 facility sub-meters.
          </div>
        </div>

        {/* Live Forecast Trajectory & Confidence Band Chart */}
        <div className="xl:col-span-8 telemetry-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
                24-Hour Live Forecast Trajectory &amp; 95% Confidence Band
              </h3>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#9CA3AF]">
              <span className="flex items-center gap-1.5">
                <span className="w-3 h-2 rounded-sm bg-[#2DD4BF]/50 border border-[#2DD4BF]" />
                Actual Elapsed
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-4 border-t-2 border-[#F59E0B]" />
                Live Simulated
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-4 border-t-2 border-dashed border-[#9CA3AF]" />
                Baseline Forecast
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-3 h-2 rounded-sm bg-[#38BDF8]/20 border border-[#38BDF8]/40" />
                95% CI Band
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-4 border-t-2 border-[#EF4444]" />
                Threshold ({threshKw.toLocaleString()} kW)
              </span>
            </div>
          </div>

          <div className="h-[330px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={trajectory} margin={{ top: 14, right: 20, left: 6, bottom: 8 }}>
                <defs>
                  <linearGradient id="liveActualGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2DD4BF" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#0F172A" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#2E2E32" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="label"
                  stroke="#9CA3AF"
                  tick={{ fill: '#9CA3AF', fontSize: 11 }}
                  tickLine={false}
                  ticks={singleDayTicks}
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
                <Tooltip content={<LiveTooltip />} />

                {/* 95% Forecast Confidence Band (transparent base + shaded band) */}
                <Area
                  type="monotone"
                  dataKey="conf_base"
                  stackId="ci"
                  stroke="none"
                  fill="transparent"
                  isAnimationActive={false}
                />
                <Area
                  type="monotone"
                  dataKey="conf_band"
                  stackId="ci"
                  stroke="none"
                  fill="#38BDF8"
                  fillOpacity={0.14}
                  isAnimationActive={false}
                />

                {/* Actual Elapsed Area */}
                <Area
                  type="monotone"
                  dataKey="actual_kw"
                  stroke="#2DD4BF"
                  strokeWidth={2.3}
                  fill="url(#liveActualGrad)"
                  isAnimationActive={false}
                  connectNulls={false}
                />

                {/* Dashed Baseline Prediction */}
                <Line
                  type="monotone"
                  dataKey="predicted_kw"
                  stroke="#9CA3AF"
                  strokeWidth={1.8}
                  strokeDasharray="5 4"
                  dot={false}
                  isAnimationActive={false}
                />

                {/* Live Simulated Prediction Line */}
                <Line
                  type="monotone"
                  dataKey="simulated_kw"
                  stroke={breachProb >= 75 || isModified ? '#F59E0B' : '#2DD4BF'}
                  strokeWidth={2.6}
                  dot={false}
                  isAnimationActive={false}
                />

                {cursorPoint && (
                  <ReferenceLine
                    x={cursorPoint.label}
                    stroke="#9CA3AF"
                    strokeDasharray="3 3"
                    strokeWidth={1.5}
                    label={{
                      value: 'NOW',
                      position: 'top',
                      fill: '#2DD4BF',
                      fontSize: 10,
                    }}
                  />
                )}

                <ReferenceLine
                  y={threshKw}
                  stroke="#EF4444"
                  strokeWidth={1.8}
                  label={{
                    value: `Threshold ${threshKw.toLocaleString()} kW`,
                    position: 'insideTopRight',
                    fill: '#FCA5A5',
                    fontSize: 11,
                  }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Subsystem Live Load & Anomaly Risk Table */}
      <div className="telemetry-card overflow-hidden">
        <div className="px-5 py-3 border-b border-[#333338] flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Subsystem Live Load, Anomaly Risk &amp; Automated Load-Shedding Matrix
          </h3>
          {breachProb > 75 && (
            <span className="px-2.5 py-0.5 rounded bg-[#EF4444]/15 border border-[#EF4444]/40 text-[11px] font-medium text-[#FCA5A5]">
              Breach Risk &gt; 75%: Automated Curtailment Active
            </span>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#18181B] text-[#9CA3AF] border-b border-[#333338]">
              <tr>
                <th className="py-2.5 px-4">Subsystem / Meter</th>
                <th className="py-2.5 px-4 text-right">Current Load</th>
                <th className="py-2.5 px-4 text-right">Predicted Peak</th>
                <th className="py-2.5 px-4 text-right">% of Threshold</th>
                <th className="py-2.5 px-4 text-right">Expected Surge</th>
                <th className="py-2.5 px-4 text-right">IsoForest Risk</th>
                <th className="py-2.5 px-4">Automated Recommendation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2E2E32]">
              {subsystems.map((sub) => (
                <tr key={sub.meter_code} className="hover:bg-[#262629] transition-colors">
                  <td className="py-3 px-4">
                    <div className="font-semibold text-[#F4F4F5]">{sub.subsystem}</div>
                    <div className="text-[10px] font-mono text-[#9CA3AF]">{sub.meter_code}</div>
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#2DD4BF]">
                    {sub.current_kw.toLocaleString()} kW
                  </td>
                  <td className="py-3 px-4 text-right font-mono font-semibold text-[#F4F4F5]">
                    {sub.predicted_peak_kw.toLocaleString()} kW
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-[#D4D4D8]">
                    {sub.pct_of_threshold.toFixed(1)}%
                  </td>
                  <td
                    className={`py-3 px-4 text-right font-mono font-semibold ${
                      sub.expected_surge_pct > 5
                        ? 'text-[#EF4444]'
                        : sub.expected_surge_pct > 0
                        ? 'text-[#F59E0B]'
                        : 'text-[#2DD4BF]'
                    }`}
                  >
                    {sub.expected_surge_pct > 0 ? '+' : ''}
                    {sub.expected_surge_pct.toFixed(1)}%
                  </td>
                  <td className="py-3 px-4 text-right font-mono">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                        sub.anomaly_risk_score > 75
                          ? 'bg-[#EF4444]/15 text-[#FCA5A5]'
                          : sub.anomaly_risk_score > 45
                          ? 'bg-[#F59E0B]/15 text-[#FDE047]'
                          : 'bg-[#2DD4BF]/15 text-[#2DD4BF]'
                      }`}
                    >
                      {sub.anomaly_risk_score.toFixed(1)}
                    </span>
                  </td>
                  <td className="py-3 px-4">
                    <span
                      className={
                        sub.shed_recommended
                          ? 'text-[#FDE047] font-medium'
                          : 'text-[#9CA3AF]'
                      }
                    >
                      {sub.recommendation}
                    </span>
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
