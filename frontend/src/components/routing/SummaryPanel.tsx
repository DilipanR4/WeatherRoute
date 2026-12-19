import React from 'react';
import { AlertOctagon, CheckCircle2, ShieldCheck, Truck } from 'lucide-react';
import { TripResponse } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { formatDuration, formatMiles } from '@/utils/formatters';

interface SummaryPanelProps {
  trip: TripResponse;
}

export const SummaryPanel: React.FC<SummaryPanelProps> = ({ trip }) => {
  const rec = trip.recommendation;
  const recommendedRoute = trip.routes.find((r) => r.id === rec?.recommended_route_id) || trip.routes[0];
  if (!recommendedRoute) return null;

  const hasWarning = Boolean(rec?.has_no_travel_warning);

  return (
    <section
      aria-label="Route Recommendation Summary"
      className={`rounded-2xl border p-5 shadow-sm ${
        hasWarning
          ? 'border-red-300 bg-red-50/70 dark:border-red-800 dark:bg-red-950/30'
          : 'border-emerald-300 bg-emerald-50/70 dark:border-emerald-800 dark:bg-emerald-950/30'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <div
            className={`rounded-xl p-2.5 ${
              hasWarning
                ? 'bg-red-100 text-red-700 dark:bg-red-900/60 dark:text-red-300'
                : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/60 dark:text-emerald-300'
            }`}
          >
            {hasWarning ? (
              <AlertOctagon className="h-6 w-6" aria-hidden="true" />
            ) : (
              <ShieldCheck className="h-6 w-6" aria-hidden="true" />
            )}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                {hasWarning ? 'Dispatch Safety Advisory' : 'Recommended Safe Route'}:{' '}
                {recommendedRoute.name}
              </h2>
              <RiskBadge
                level={recommendedRoute.risk_summary.max_risk_level}
                score={recommendedRoute.risk_summary.average_risk_score}
              />
            </div>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
              {rec?.explanation}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs font-semibold text-slate-700 dark:text-slate-300">
          <span className="inline-flex items-center gap-1.5 rounded-lg bg-white/80 px-3 py-1.5 dark:bg-slate-900/80">
            <Truck className="h-4 w-4 text-sky-600" aria-hidden="true" />
            Load: {trip.load_weight_lbs.toLocaleString()} lbs
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-lg bg-white/80 px-3 py-1.5 dark:bg-slate-900/80">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
            {formatMiles(recommendedRoute.distance_miles)} •{' '}
            {formatDuration(
              recommendedRoute.traffic_duration_seconds || recommendedRoute.duration_seconds
            )}
          </span>
        </div>
      </div>
    </section>
  );
};
