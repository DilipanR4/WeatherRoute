import React from 'react';
import { motion } from 'framer-motion';
import { Award, Clock, Fuel, Navigation, ShieldAlert } from 'lucide-react';
import { RouteItem } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { estimateFuelAndWeatherEta } from '@/utils/exportDispatch';
import { formatDuration, formatMiles } from '@/utils/formatters';

interface RouteCardProps {
  route: RouteItem;
  isSelected: boolean;
  onSelect: (routeId: string) => void;
  loadWeightLbs?: number;
}

export const RouteCard: React.FC<RouteCardProps> = ({
  route,
  isSelected,
  onSelect,
  loadWeightLbs = 38_000,
}) => {
  const fuelEta = estimateFuelAndWeatherEta(route, loadWeightLbs);

  return (
    <motion.div
      layout
      whileHover={{ y: -2 }}
      transition={{ duration: 0.18 }}
    >
      <button
        type="button"
        onClick={() => onSelect(route.id)}
        aria-pressed={isSelected}
        className={`w-full rounded-2xl border p-4 text-left transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${
          isSelected
            ? 'border-sky-500 bg-sky-50/70 shadow-md ring-2 ring-sky-500/30 dark:border-sky-400 dark:bg-sky-950/30'
            : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700'
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white dark:bg-slate-100 dark:text-slate-900">
                #{route.rank}
              </span>
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {route.name}
              </h3>
            </div>
            {route.is_recommended && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                <Award className="h-3 w-3" aria-hidden="true" />
                Safest Recommended Route
              </span>
            )}
          </div>
          <RiskBadge
            level={route.risk_summary.max_risk_level}
            score={route.risk_summary.average_risk_score}
            size="sm"
          />
        </div>

        <div className="mt-3 grid grid-cols-3 gap-2 text-xs text-slate-600 dark:text-slate-300">
          <div className="flex items-center gap-1">
            <Navigation className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <span className="font-medium">{formatMiles(route.distance_miles)}</span>
          </div>
          <div className="flex items-center gap-1">
            <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <span className="font-medium">
              {formatDuration(fuelEta.weatherAdjustedDurationSeconds)}
              {fuelEta.weatherDelayMinutes > 0 && (
                <span className="ml-1 text-[10px] font-semibold text-amber-600">
                  (+{fuelEta.weatherDelayMinutes}m wx)
                </span>
              )}
            </span>
          </div>
          <div className="flex items-center gap-1">
            <ShieldAlert className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <span className="font-medium">
              {route.risk_summary.severe_miles + route.risk_summary.no_travel_miles > 0
                ? `${(route.risk_summary.severe_miles + route.risk_summary.no_travel_miles).toFixed(1)} sev mi`
                : `${route.risk_summary.high_miles.toFixed(1)} high mi`}
            </span>
          </div>
        </div>

        <div className="mt-2 flex items-center justify-between rounded-lg border border-[#e8eaed] bg-[#f8f9fa] px-2.5 py-1.5 text-[11px] text-[#5f6368] dark:border-slate-800 dark:bg-slate-950/50 dark:text-slate-300">
          <span className="flex items-center gap-1 font-medium">
            <Fuel className="h-3.5 w-3.5 text-[#1a73e8]" aria-hidden="true" />
            Est. {fuelEta.estimatedLiters} L ({fuelEta.effectiveMpg} mpg)
          </span>
          <span className="font-semibold text-[#202124] dark:text-slate-100">
            ~₹{fuelEta.estimatedCostInr.toLocaleString()}
          </span>
        </div>

        <div className="mt-2 grid grid-cols-4 gap-1 rounded-lg bg-slate-100 p-1.5 text-center text-[10px] font-semibold dark:bg-slate-800/70">
          <div className="text-emerald-700 dark:text-emerald-400">
            Low {route.risk_summary.low_miles.toFixed(0)}m
          </div>
          <div className="text-amber-700 dark:text-amber-400">
            Mod {route.risk_summary.moderate_miles.toFixed(0)}m
          </div>
          <div className="text-orange-700 dark:text-orange-400">
            High {route.risk_summary.high_miles.toFixed(0)}m
          </div>
          <div className="text-red-700 dark:text-red-400">
            Sev+ {(route.risk_summary.severe_miles + route.risk_summary.no_travel_miles).toFixed(0)}m
          </div>
        </div>
      </button>
    </motion.div>
  );
};
