import React from 'react';
import { CloudRain, CloudSnow, Eye, Thermometer, Wind } from 'lucide-react';
import { CheckpointItem } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { formatLocalEta } from '@/utils/formatters';

interface WeatherCardProps {
  checkpoint: CheckpointItem;
  forecastPreviewLabel?: string | null;
}

export const WeatherCard: React.FC<WeatherCardProps> = ({ checkpoint, forecastPreviewLabel }) => {
  const wx = checkpoint.weather;
  if (!wx) return null;

  return (
    <div className="rounded-2xl border border-[#dadce0] bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-[#5f6368] dark:text-slate-400">
            Mile {checkpoint.distance_from_origin_miles.toFixed(1)} • {checkpoint.timezone_name}
          </p>
          <p className="text-sm font-bold text-[#202124] dark:text-slate-100">
            ETA {formatLocalEta(checkpoint.eta_local_iso, checkpoint.timezone_name)}
          </p>
          {forecastPreviewLabel && (
            <p className="mt-0.5 text-[11px] font-semibold text-[#1a73e8]">
              {forecastPreviewLabel}
            </p>
          )}
        </div>
        <RiskBadge level={checkpoint.risk.risk_level} score={checkpoint.risk.risk_score} size="sm" />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3">
        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
          <Thermometer className="h-4 w-4 text-sky-500" aria-hidden="true" />
          <span>{wx.temperature_f.toFixed(0)}°F ({wx.condition_label})</span>
        </div>
        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
          <Wind className="h-4 w-4 text-indigo-500" aria-hidden="true" />
          <span>{wx.wind_speed_mph.toFixed(1)} mph (gust {wx.wind_gust_mph.toFixed(0)})</span>
        </div>
        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
          <CloudRain className="h-4 w-4 text-blue-500" aria-hidden="true" />
          <span>Rain {wx.rain_in_hr.toFixed(2)} in/hr</span>
        </div>
        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
          <CloudSnow className="h-4 w-4 text-cyan-500" aria-hidden="true" />
          <span>Snow {wx.snow_in_hr.toFixed(2)} in/hr</span>
        </div>
        <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300">
          <Eye className="h-4 w-4 text-slate-500" aria-hidden="true" />
          <span>Vis {wx.visibility_miles.toFixed(1)} mi</span>
        </div>
      </div>

      {checkpoint.risk.load_rule_triggered && (
        <div className="mt-3 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs font-semibold text-red-800 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300">
          Load Rule Triggered: {checkpoint.risk.load_rule_triggered}
        </div>
      )}
    </div>
  );
};
