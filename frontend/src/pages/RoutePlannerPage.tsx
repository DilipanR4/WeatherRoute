import React, { useMemo, useState } from 'react';
import {
  Calendar,
  Clock,
  Copy,
  Download,
  ExternalLink,
  Info,
  MapPin,
  MessageCircle,
  Navigation,
  Plus,
  Printer,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { RoutePlannerSkeleton } from '@/components/ui/LoadingSkeletons';
import { RouteCard } from '@/components/routing/RouteCard';
import { SummaryPanel } from '@/components/routing/SummaryPanel';
import { Timeline } from '@/components/routing/Timeline';
import { WeatherCard } from '@/components/routing/WeatherCard';
import { CheckpointTable } from '@/components/routing/CheckpointTable';
import { MilepostProfile } from '@/components/routing/MilepostProfile';
import { RouteMap } from '@/components/map/RouteMap';
import { ForecastSlider } from '@/components/map/ForecastSlider';
import {
  useDepartureWindowsMutation,
  useHeatmap48hQuery,
  usePlanRoutesMutation,
  useSafeStopsQuery,
} from '@/hooks/useRouteQueries';
import { useRoutingStore } from '@/store/useRoutingStore';
import { useToastStore } from '@/store/useToastStore';
import { buildDriverShareText, exportRouteAsGpx } from '@/utils/exportDispatch';
import { getDefaultDepartureLocalInput } from '@/utils/formatters';

export const RoutePlannerPage: React.FC = () => {
  const [origin, setOrigin] = useState('Mumbai, India');
  const [destination, setDestination] = useState('Pune, India');
  const [waypoints, setWaypoints] = useState<string[]>([]);
  const [departureLocal, setDepartureLocal] = useState(getDefaultDepartureLocalInput);
  const [loadWeightLbs, setLoadWeightLbs] = useState('38000');
  const [intervalMiles, setIntervalMiles] = useState<10 | 25 | 50>(25);
  const [expectedSpeed, setExpectedSpeed] = useState('58');
  const [avoidTolls, setAvoidTolls] = useState(false);
  const [rulesModalOpen, setRulesModalOpen] = useState(false);
  const [safeStopsEnabled, setSafeStopsEnabled] = useState(false);

  const addToast = useToastStore((s) => s.addToast);
  const planMutation = usePlanRoutesMutation();
  const windowsMutation = useDepartureWindowsMutation();

  const {
    activeTrip,
    selectedRouteId,
    selectedCheckpointId,
    forecastHourOffset,
    showHeatmap,
    isHeatmapPlaying,
    setSelectedRouteId,
    setSelectedCheckpointId,
    setForecastHourOffset,
    setShowHeatmap,
    setIsHeatmapPlaying,
  } = useRoutingStore();

  const selectedRoute = useMemo(() => {
    if (!activeTrip) return null;
    return (
      activeTrip.routes.find((r) => r.id === selectedRouteId) || activeTrip.routes[0] || null
    );
  }, [activeTrip, selectedRouteId]);

  const selectedCheckpoint = useMemo(() => {
    if (!selectedRoute) return null;
    return (
      selectedRoute.checkpoints.find((c) => c.id === selectedCheckpointId) ||
      selectedRoute.checkpoints[0] ||
      null
    );
  }, [selectedRoute, selectedCheckpointId]);

  const heatmapBounds = useMemo(() => {
    if (!activeTrip) return null;
    const allCoords = activeTrip.routes.flatMap((r) => r.geometry);
    if (allCoords.length === 0) return null;
    const lats = allCoords.map((c) => c[0]);
    const lons = allCoords.map((c) => c[1]);
    return {
      sw_lat: Math.min(...lats) - 0.3,
      sw_lon: Math.min(...lons) - 0.3,
      ne_lat: Math.max(...lats) + 0.3,
      ne_lon: Math.max(...lons) + 0.3,
    };
  }, [activeTrip]);

  const heatmapQuery = useHeatmap48hQuery(heatmapBounds, Boolean(activeTrip && showHeatmap));
  const currentHeatmapPoints = useMemo(() => {
    const frame = heatmapQuery.data?.frames[forecastHourOffset];
    return frame?.points ?? [];
  }, [heatmapQuery.data, forecastHourOffset]);

  const buildPayload = () => ({
    origin: origin.trim(),
    destination: destination.trim(),
    waypoints: waypoints.map((w) => w.trim()).filter(Boolean),
    departure_time: new Date(departureLocal).toISOString(),
    load_weight_lbs: Number(loadWeightLbs),
    checkpoint_interval_miles: intervalMiles,
    expected_speed_mph: expectedSpeed ? Number(expectedSpeed) : null,
    avoid_tolls: avoidTolls,
  });

  const safeStopAnchor = useMemo(() => {
    if (!selectedRoute) return null;
    const hazardIdx = selectedRoute.checkpoints.findIndex((c) =>
      ['High', 'Severe', 'No Travel'].includes(c.risk.risk_level)
    );
    if (hazardIdx > 0) return selectedRoute.checkpoints[hazardIdx - 1];
    if (hazardIdx === 0) return selectedRoute.checkpoints[0];
    return selectedCheckpoint;
  }, [selectedRoute, selectedCheckpoint]);

  const safeStopsQuery = useSafeStopsQuery(
    safeStopAnchor?.lat ?? null,
    safeStopAnchor?.lon ?? null,
    Boolean(selectedRoute && (safeStopsEnabled || ['High', 'Severe', 'No Travel'].includes(selectedRoute.risk_summary.max_risk_level)))
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const idempotencyKey =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : undefined;

    planMutation.mutate({
      payload: buildPayload(),
      idempotencyKey,
    });
  };

  const handleScanDepartureWindows = () => {
    windowsMutation.mutate(buildPayload());
  };

  const applyDepartureIso = (isoUtc: string) => {
    const dt = new Date(isoUtc);
    const localIso = new Date(dt.getTime() - dt.getTimezoneOffset() * 60000)
      .toISOString()
      .slice(0, 16);
    setDepartureLocal(localIso);
  };

  return (
    <div className="space-y-6">
      {/* Header + Rules Reference */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 dark:text-slate-100">
            Weather-Aware Corridor Dispatch
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Evaluate 3 alternative truck corridors against ETA-aligned weather forecasts and cargo load rules.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          leftIcon={<Info className="h-4 w-4" />}
          onClick={() => setRulesModalOpen(true)}
        >
          Safety & Load Rules
        </Button>
      </div>

      {/* Trip Input Form */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6">
          <div className="lg:col-span-2">
            <Input
              label="Origin"
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
              required
              leftIcon={<MapPin className="h-4 w-4" />}
              placeholder="e.g., Denver, CO"
            />
          </div>
          <div className="lg:col-span-2">
            <Input
              label="Destination"
              value={destination}
              onChange={(e) => setDestination(e.target.value)}
              required
              leftIcon={<Navigation className="h-4 w-4" />}
              placeholder="e.g., Pune, India"
            />
          </div>
          <div>
            <Input
              label="Departure Date & Time"
              type="datetime-local"
              value={departureLocal}
              onChange={(e) => setDepartureLocal(e.target.value)}
              required
              leftIcon={<Calendar className="h-4 w-4" />}
            />
          </div>
          <div>
            <Input
              label="Truck Load (lbs)"
              type="number"
              min={0}
              max={160000}
              step={500}
              value={loadWeightLbs}
              onChange={(e) => setLoadWeightLbs(e.target.value)}
              required
              leftIcon={<Scale className="h-4 w-4" />}
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-end justify-between gap-4 border-t border-slate-100 pt-4 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-4">
            <div className="space-y-1">
              <span className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                Checkpoint Sampling
              </span>
              <div className="flex gap-1.5" role="group" aria-label="Checkpoint interval miles">
                {([10, 25, 50] as const).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => setIntervalMiles(val)}
                    aria-pressed={intervalMiles === val}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors ${
                      intervalMiles === val
                        ? 'border-sky-600 bg-sky-600 text-white'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300'
                    }`}
                  >
                    {val} mi
                  </button>
                ))}
              </div>
            </div>

            <div className="w-36">
              <Input
                label="Avg Speed (mph)"
                type="number"
                min={20}
                max={80}
                value={expectedSpeed}
                onChange={(e) => setExpectedSpeed(e.target.value)}
              />
            </div>

            <label className="flex items-center gap-2 pt-5 text-xs font-semibold text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={avoidTolls}
                onChange={(e) => setAvoidTolls(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-sky-600 focus:ring-sky-500"
              />
              Avoid Tollways
            </label>

            {waypoints.length < 3 && (
              <div className="pt-4">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  leftIcon={<Plus className="h-3.5 w-3.5" />}
                  onClick={() => setWaypoints((prev) => [...prev, ''])}
                >
                  Add Stop
                </Button>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="lg"
              leftIcon={<Clock className="h-4 w-4" />}
              isLoading={windowsMutation.isPending}
              onClick={handleScanDepartureWindows}
            >
              Find Safe Window
            </Button>
            <Button type="submit" size="lg" isLoading={planMutation.isPending}>
              Evaluate 3 Safe Routes
            </Button>
          </div>
        </div>

        {waypoints.length > 0 && (
          <div className="mt-4 grid grid-cols-1 gap-3 border-t border-[#e8eaed] pt-3 sm:grid-cols-3 dark:border-slate-800">
            {waypoints.map((wp, idx) => (
              <div key={idx} className="flex items-end gap-2">
                <div className="flex-1">
                  <Input
                    label={`Intermediate Stop ${idx + 1}`}
                    value={wp}
                    onChange={(e) =>
                      setWaypoints((prev) =>
                        prev.map((item, i) => (i === idx ? e.target.value : item))
                      )
                    }
                    placeholder="e.g., Lonavala, India"
                    leftIcon={<MapPin className="h-3.5 w-3.5" />}
                  />
                </div>
                <button
                  type="button"
                  aria-label={`Remove stop ${idx + 1}`}
                  onClick={() => setWaypoints((prev) => prev.filter((_, i) => i !== idx))}
                  className="mb-1 rounded-lg border border-[#dadce0] p-2 text-[#5f6368] hover:bg-red-50 hover:text-red-600 dark:border-slate-700"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </form>

      {/* Optimal Departure Windows Strip */}
      {windowsMutation.data && (
        <section
          aria-label="Optimal Departure Window Recommendations"
          className="rounded-2xl border border-[#dadce0] bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#202124] dark:text-slate-100">
                <Clock className="h-4 w-4 text-[#1a73e8]" />
                Optimal Departure Window Scan (+0h to +12h)
              </h2>
              <p className="text-xs text-[#5f6368] dark:text-slate-400">
                {windowsMutation.data.earliest_safe_departure_utc
                  ? `Earliest safe departure: ${new Date(
                      windowsMutation.data.earliest_safe_departure_utc
                    ).toLocaleString()}`
                  : 'No completely Low/Moderate window in the next 12h — lowest-risk window highlighted.'}
              </p>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
            {windowsMutation.data.windows.map((win) => {
              const isBest =
                win.offset_hours === windowsMutation.data?.best_window.offset_hours;
              return (
                <button
                  key={win.offset_hours}
                  type="button"
                  onClick={() => applyDepartureIso(win.departure_time_utc)}
                  className={`flex flex-col items-start gap-1 rounded-xl border p-2.5 text-left transition-all ${
                    isBest
                      ? 'border-[#1a73e8] bg-[#e8f0fe]/60 ring-1 ring-[#1a73e8] dark:bg-sky-950/40'
                      : 'border-[#dadce0] bg-white hover:bg-[#f8f9fa] dark:border-slate-700 dark:bg-slate-900'
                  }`}
                >
                  <div className="flex w-full items-center justify-between">
                    <span className="text-xs font-bold text-[#202124] dark:text-slate-100">
                      +{win.offset_hours}h
                    </span>
                    {isBest && (
                      <span className="rounded bg-[#1a73e8] px-1.5 py-0.5 text-[9px] font-bold text-white">
                        BEST
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-[#5f6368] dark:text-slate-400">
                    {new Date(win.departure_time_utc).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                  <RiskBadge level={win.max_risk_level} size="sm" />
                  <span className="text-[10px] text-[#5f6368] dark:text-slate-400">
                    Avg risk: {win.average_risk_score.toFixed(0)}
                  </span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {planMutation.isPending && <RoutePlannerSkeleton />}

      {!planMutation.isPending && activeTrip && (
        <div className="space-y-6">
          <SummaryPanel trip={activeTrip} />

          {/* 3 Alternative Route Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {activeTrip.routes.map((route) => (
              <RouteCard
                key={route.id}
                route={route}
                isSelected={route.id === selectedRoute?.id}
                onSelect={setSelectedRouteId}
                loadWeightLbs={activeTrip.load_weight_lbs}
              />
            ))}
          </div>

          {/* Map + Heatmap Slider + Checkpoint Inspector */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <RouteMap
                routes={activeTrip.routes}
                selectedRouteId={selectedRoute?.id ?? null}
                selectedCheckpointId={selectedCheckpoint?.id ?? null}
                onSelectRoute={setSelectedRouteId}
                onSelectCheckpoint={setSelectedCheckpointId}
                heatmapPoints={currentHeatmapPoints}
                showHeatmap={showHeatmap}
                safeStops={safeStopsQuery.data?.stops ?? []}
              />
              <ForecastSlider
                hourOffset={forecastHourOffset}
                onChangeHour={setForecastHourOffset}
                startTimeIso={heatmapQuery.data?.start_time_utc || activeTrip.departure_time_utc}
                showHeatmap={showHeatmap}
                onToggleHeatmap={setShowHeatmap}
                isPlaying={isHeatmapPlaying}
                onTogglePlay={setIsHeatmapPlaying}
                isLoading={heatmapQuery.isLoading}
              />
            </div>

            <div className="space-y-4">
              {selectedCheckpoint && <WeatherCard checkpoint={selectedCheckpoint} />}
              {selectedRoute && (
                <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                  <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                    Corridor Risk Breakdown
                  </h3>
                  <dl className="mt-3 space-y-2 text-xs">
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Low Risk Miles</dt>
                      <dd className="font-semibold text-emerald-600">
                        {selectedRoute.risk_summary.low_miles.toFixed(1)} mi
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Moderate Risk Miles</dt>
                      <dd className="font-semibold text-amber-600">
                        {selectedRoute.risk_summary.moderate_miles.toFixed(1)} mi
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">High Risk Miles</dt>
                      <dd className="font-semibold text-orange-600">
                        {selectedRoute.risk_summary.high_miles.toFixed(1)} mi
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">Severe Risk Miles</dt>
                      <dd className="font-semibold text-red-600">
                        {selectedRoute.risk_summary.severe_miles.toFixed(1)} mi
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-500">No-Travel Miles</dt>
                      <dd className="font-semibold text-rose-700">
                        {selectedRoute.risk_summary.no_travel_miles.toFixed(1)} mi
                      </dd>
                    </div>
                  </dl>
                </div>
              )}

              {/* Safe Pull-Over / Truck Stop Finder */}
              {selectedRoute && (
                <div className="rounded-2xl border border-[#dadce0] bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#202124] dark:text-slate-100">
                      <ShieldCheck className="h-4 w-4 text-[#1a73e8]" />
                      Safe Pull-Over Stops
                    </h3>
                    {!safeStopsEnabled && (
                      <button
                        type="button"
                        onClick={() => setSafeStopsEnabled(true)}
                        className="text-xs font-semibold text-[#1a73e8] hover:underline"
                      >
                        Scan Nearby
                      </button>
                    )}
                  </div>
                  <p className="mt-1 text-[11px] text-[#5f6368] dark:text-slate-400">
                    Nearest truck plazas &amp; rest areas near Mile{' '}
                    {safeStopAnchor?.distance_from_origin_miles.toFixed(0) ?? '0'}
                    {['High', 'Severe', 'No Travel'].includes(selectedRoute.risk_summary.max_risk_level)
                      ? ' (before hazard zone)'
                      : ''}
                    .
                  </p>
                  {safeStopsQuery.isLoading && (
                    <p className="mt-2 text-xs text-[#5f6368]">Searching highway stops...</p>
                  )}
                  {safeStopsQuery.data && safeStopsQuery.data.stops.length > 0 && (
                    <ul className="mt-3 space-y-2">
                      {safeStopsQuery.data.stops.map((stop, idx) => (
                        <li
                          key={`${stop.name}-${idx}`}
                          className="flex items-center justify-between gap-2 rounded-lg border border-[#e8eaed] bg-[#f8f9fa] px-2.5 py-2 text-xs dark:border-slate-800 dark:bg-slate-950/60"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-[#202124] dark:text-slate-100">
                              {stop.name}
                            </p>
                            <p className="text-[10px] text-[#5f6368]">
                              {stop.category} • {stop.distance_miles.toFixed(1)} mi
                            </p>
                          </div>
                          <a
                            href={`https://www.google.com/maps/search/?api=1&query=${stop.lat},${stop.lon}`}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex shrink-0 items-center gap-1 rounded px-2 py-1 text-[11px] font-semibold text-[#1a73e8] hover:bg-[#e8f0fe]"
                          >
                            Map <ExternalLink className="h-3 w-3" />
                          </a>
                        </li>
                      ))}
                    </ul>
                  )}
                  {safeStopsQuery.data && safeStopsQuery.data.stops.length === 0 && (
                    <p className="mt-2 text-xs text-[#5f6368]">
                      No mapped rest plazas found within 15 km of this checkpoint.
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>

          {selectedRoute && (
            <>
              <div className="no-print flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#dadce0] bg-white px-4 py-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <span className="text-xs font-semibold text-[#5f6368] dark:text-slate-300">
                  Dispatch Packet for <strong className="text-[#202124] dark:text-slate-100">{selectedRoute.name}</strong>
                </span>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    leftIcon={<MessageCircle className="h-3.5 w-3.5 text-emerald-600" />}
                    onClick={() => {
                      const text = buildDriverShareText(
                        selectedRoute,
                        activeTrip.origin.label,
                        activeTrip.destination.label,
                        activeTrip.load_weight_lbs,
                        waypoints,
                        safeStopsQuery.data?.stops[0]?.name
                      );
                      window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener,noreferrer');
                    }}
                  >
                    WhatsApp Driver
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    leftIcon={<Copy className="h-3.5 w-3.5" />}
                    onClick={async () => {
                      const text = buildDriverShareText(
                        selectedRoute,
                        activeTrip.origin.label,
                        activeTrip.destination.label,
                        activeTrip.load_weight_lbs,
                        waypoints,
                        safeStopsQuery.data?.stops[0]?.name
                      );
                      try {
                        if (navigator.clipboard?.writeText) {
                          await navigator.clipboard.writeText(text);
                        } else {
                          const ta = document.createElement('textarea');
                          ta.value = text;
                          document.body.appendChild(ta);
                          ta.select();
                          document.execCommand('copy');
                          document.body.removeChild(ta);
                        }
                        addToast({
                          type: 'success',
                          title: 'Copied to Clipboard',
                          message: 'Driver dispatch brief copied for SMS or WhatsApp.',
                        });
                      } catch {
                        addToast({
                          type: 'error',
                          title: 'Copy Failed',
                          message: 'Could not access clipboard in this browser context.',
                        });
                      }
                    }}
                  >
                    Copy Brief
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    leftIcon={<Download className="h-3.5 w-3.5" />}
                    onClick={() =>
                      exportRouteAsGpx(
                        selectedRoute,
                        activeTrip.origin.label,
                        activeTrip.destination.label
                      )
                    }
                  >
                    Export GPX
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    leftIcon={<Printer className="h-3.5 w-3.5" />}
                    onClick={() => window.print()}
                  >
                    Print Safety Brief
                  </Button>
                </div>
              </div>

              <MilepostProfile
                checkpoints={selectedRoute.checkpoints}
                plannedLoadWeightLbs={activeTrip.load_weight_lbs}
                selectedCheckpointId={selectedCheckpoint?.id ?? null}
                onSelectCheckpoint={setSelectedCheckpointId}
              />
              <Timeline
                checkpoints={selectedRoute.checkpoints}
                selectedCheckpointId={selectedCheckpoint?.id ?? null}
                onSelectCheckpoint={setSelectedCheckpointId}
              />
              <CheckpointTable
                checkpoints={selectedRoute.checkpoints}
                selectedCheckpointId={selectedCheckpoint?.id ?? null}
                onSelectCheckpoint={setSelectedCheckpointId}
              />
            </>
          )}
        </div>
      )}

      {/* Safety & Load Rules Reference Modal */}
      <Modal
        isOpen={rulesModalOpen}
        onClose={() => setRulesModalOpen(false)}
        title="Truck Weather Risk & Load Rules"
      >
        <div className="space-y-4 text-xs text-slate-700 dark:text-slate-300">
          <div>
            <h4 className="font-bold text-slate-900 dark:text-slate-100">Wind Speed (mph)</h4>
            <p>&lt;25 Low • 25–34 Moderate • 35–44 High • 45–54 Severe • 55+ No Travel</p>
          </div>
          <div>
            <h4 className="font-bold text-slate-900 dark:text-slate-100">Rain Rate (in/hr)</h4>
            <p>&lt;0.10 Low • 0.10–0.25 Moderate • 0.25–0.50 High • 0.50–1.0 Severe • &gt;1.0 No Travel</p>
          </div>
          <div>
            <h4 className="font-bold text-slate-900 dark:text-slate-100">Snow Rate (in/hr)</h4>
            <p>&lt;0.5 Low • 0.5–1.0 Moderate • 1.0–2.0 High • 2.0–3.0 Severe • &gt;3.0 No Travel</p>
          </div>
          <div className="rounded-xl bg-amber-50 p-3 dark:bg-amber-950/40">
            <h4 className="font-bold text-amber-900 dark:text-amber-300">Load Weight &amp; Hazard Overrides</h4>
            <ul className="mt-1 list-disc pl-4 space-y-1">
              <li>55+ mph wind: Always <strong>No Travel</strong></li>
              <li>45–54 mph wind &amp; load &gt; 30,000 lbs: Elevated to <strong>No Travel</strong></li>
              <li>35–44 mph wind &amp; load &gt; 40,000 lbs: Elevated to <strong>Severe</strong></li>
              <li>38+ mph wind &amp; light/empty trailer (&lt; 15,000 lbs): Elevated to <strong>Severe</strong> (rollover risk)</li>
              <li>Freezing rain (&le; 32°F + rain &gt; 0): <strong>Black Ice Risk</strong> (High / Severe)</li>
              <li>Visibility &lt; 0.25 mi: <strong>No Travel</strong> (Whiteout / Dense Fog)</li>
            </ul>
          </div>
        </div>
      </Modal>
    </div>
  );
};
export default RoutePlannerPage;
