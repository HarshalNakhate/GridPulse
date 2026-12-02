const API_BASE = '/api';

async function fetchJson(path) {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  getHealth: () => fetchJson('/health'),
  getFacilities: () => fetchJson('/facilities'),
  getSummary: (facilityId, anchorDate) =>
    fetchJson(`/dashboard/summary?facility_id=${facilityId}&anchor_date=${encodeURIComponent(anchorDate)}`),
  getTimeseries: ({ facilityId, timeframe, anchorDate, startDate, endDate }) => {
    const params = new URLSearchParams({
      facility_id: String(facilityId),
      timeframe,
      anchor_date: anchorDate,
    });
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    return fetchJson(`/dashboard/timeseries?${params.toString()}`);
  },
  getAnomalies: ({ facilityId = 0, anomalyType = 'ALL', subsystem = 'ALL', limit = 150 } = {}) => {
    const params = new URLSearchParams({
      facility_id: String(facilityId),
      anomaly_type: anomalyType,
      subsystem,
      limit: String(limit),
    });
    return fetchJson(`/anomalies?${params.toString()}`);
  },
  getSeasonalPatterns: (facilityId) =>
    fetchJson(`/seasonal-patterns?facility_id=${facilityId}`),
  getCostComparison: () => fetchJson('/cost-comparison'),
  getLivePredictions: ({
    facilityId,
    tempOffsetC = 0,
    hvacLoadPct = 0,
    machineryShiftPct = 0,
    tick = 0,
  }) => {
    const params = new URLSearchParams({
      facility_id: String(facilityId),
      temp_offset_c: String(tempOffsetC),
      hvac_load_pct: String(hvacLoadPct),
      machinery_shift_pct: String(machineryShiftPct),
      tick: String(tick),
    });
    return fetchJson(`/predictions/live?${params.toString()}`);
  },
};
