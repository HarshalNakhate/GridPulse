import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CalendarRange,
  Cpu,
  DollarSign,
  Factory,
  Radio,
} from 'lucide-react';
import { api } from './api/client';
import CurrentDemandCard from './components/CurrentDemandCard';
import PeakForecastCard from './components/PeakForecastCard';
import DailyConsumptionRingCard from './components/DailyConsumptionRingCard';
import MainLoadChart from './components/MainLoadChart';
import LivePredictionsView from './components/LivePredictionsView';
import AnomalyLogView from './components/AnomalyLogView';
import SeasonalPatternsView from './components/SeasonalPatternsView';
import CostComparisonView from './components/CostComparisonView';

const DEFAULT_DATE = '2026-12-01';

const NAV_TABS = [
  { id: 'live', label: 'Live Load & Peak Dashboard', icon: Activity },
  { id: 'predictions', label: 'Live Predictions', icon: Cpu, liveBadge: true },
  { id: 'anomalies', label: 'Anomaly Detection Log', icon: AlertTriangle },
  { id: 'seasonal', label: 'Seasonal & Tariff Patterns', icon: CalendarRange },
  { id: 'costs', label: 'Cost & Facility Comparison', icon: DollarSign },
];

function shiftIsoDate(dateStr, days) {
  const dt = new Date(`${dateStr}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  const clamped = dt > new Date('2026-12-01T00:00:00Z')
    ? new Date('2026-12-01T00:00:00Z')
    : dt;
  return clamped.toISOString().slice(0, 10);
}

export default function App() {
  const [activeTab, setActiveTab] = useState('live');
  const [facilities, setFacilities] = useState([]);
  const [facilityId, setFacilityId] = useState(1);

  const [anchorDate, setAnchorDate] = useState(DEFAULT_DATE);
  const [timeframe, setTimeframe] = useState('today');
  const [customRange, setCustomRange] = useState({
    start: '2026-11-24',
    end: '2026-12-01',
  });

  const [summary, setSummary] = useState(null);
  const [timeseries, setTimeseries] = useState(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api
      .getFacilities()
      .then((rows) => {
        setFacilities(rows);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getSummary(facilityId, anchorDate)
      .then((res) => {
        if (active) {
          setSummary(res);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, [facilityId, anchorDate]);

  useEffect(() => {
    let active = true;
    setLoadingChart(true);
    api
      .getTimeseries({
        facilityId,
        timeframe,
        anchorDate,
        startDate: customRange.start,
        endDate: customRange.end,
      })
      .then((res) => {
        if (active) setTimeseries(res);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoadingChart(false);
      });
    return () => {
      active = false;
    };
  }, [facilityId, timeframe, anchorDate, customRange]);

  const handleTimeframeChange = (tf) => {
    setTimeframe(tf);
    if (tf === 'today') {
      setAnchorDate(DEFAULT_DATE);
    } else if (tf === 'yesterday') {
      setAnchorDate(DEFAULT_DATE);
    }
  };

  const handleShiftDate = (delta) => {
    if (timeframe === 'yesterday') {
      setTimeframe('today');
      setAnchorDate(shiftIsoDate(anchorDate, delta - 1));
    } else {
      setAnchorDate(shiftIsoDate(anchorDate, delta));
    }
  };

  const currentFacility =
    facilities.find((f) => f.facility_id === facilityId) || summary?.facility;

  return (
    <div className="min-h-screen bg-[#141414] text-[#F4F4F5] flex flex-col">
      {/* Top Industrial Telemetry Header */}
      <header className="sticky top-0 z-30 bg-[#18181B]/95 backdrop-blur border-b border-[#333338]">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[#222225] border border-[#333338] flex items-center justify-center">
              <Radio className="w-5 h-5 text-[#38BDF8]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-[#F4F4F5]">
                  GridPulse
                </h1>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#7CB342]/15 border border-[#7CB342]/30 text-[10px] font-medium text-[#7CB342]">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#7CB342] animate-pulse" />
                  LIVE TELEMETRY
                </span>
              </div>
              <p className="text-[11px] text-[#9CA3AF]">
                Smart Electricity Usage, Peak Demand &amp; Anomaly Analytics
              </p>
            </div>
          </div>

          {/* Facility Selector */}
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 bg-[#222225] border border-[#333338] rounded-md px-3 py-1.5">
              <Factory className="w-4 h-4 text-[#9CA3AF]" />
              <select
                value={facilityId}
                onChange={(e) => setFacilityId(Number(e.target.value))}
                className="bg-transparent text-xs font-medium text-[#F4F4F5] focus:outline-none cursor-pointer"
              >
                {facilities.map((f) => (
                  <option key={f.facility_id} value={f.facility_id} className="bg-[#222225]">
                    {f.facility_name} ({f.region})
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* Secondary Navigation Tabs */}
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 border-t border-[#2E2E32]">
          <nav className="flex items-center gap-1 overflow-x-auto">
            {NAV_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-4 py-2.5 text-xs font-medium border-b-2 transition-colors whitespace-nowrap ${
                    isActive
                      ? 'border-[#38BDF8] text-[#F4F4F5] bg-[#222225]/50'
                      : 'border-transparent text-[#9CA3AF] hover:text-[#F4F4F5]'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#38BDF8]' : ''}`} />
                  {tab.label}
                  {tab.liveBadge && (
                    <span className="w-1.5 h-1.5 rounded-full bg-[#2DD4BF] animate-pulse" />
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-5 space-y-5">
        {error && (
          <div className="p-3 rounded-lg bg-[#E53935]/15 border border-[#E53935]/40 text-xs text-[#FCA5A5]">
            Backend connection error: {error}. Ensure FastAPI server is running on port 8000.
          </div>
        )}

        {activeTab === 'live' && (
          <>
            {/* Top 3-Card Telemetry Row */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <CurrentDemandCard data={summary?.current_demand} />
              <PeakForecastCard data={summary?.peak_demand_forecast} />
              <DailyConsumptionRingCard data={summary?.daily_consumption} />
            </div>

            {/* Bottom Main Load Curve & Sub-Meter Breakdown Panel */}
            <MainLoadChart
              timeseries={timeseries}
              timeframe={timeframe}
              onTimeframeChange={handleTimeframeChange}
              onShiftDate={handleShiftDate}
              customRange={customRange}
              onCustomRangeChange={setCustomRange}
              loading={loadingChart}
            />
          </>
        )}

        {activeTab === 'predictions' && (
          <LivePredictionsView
            facilityId={facilityId}
            facilityName={currentFacility?.facility_name || 'Facility'}
          />
        )}

        {activeTab === 'anomalies' && <AnomalyLogView facilities={facilities} />}

        {activeTab === 'seasonal' && (
          <SeasonalPatternsView
            facilityId={facilityId}
            facilityName={currentFacility?.facility_name || 'Facility'}
          />
        )}

        {activeTab === 'costs' && <CostComparisonView />}
      </main>
    </div>
  );
}
