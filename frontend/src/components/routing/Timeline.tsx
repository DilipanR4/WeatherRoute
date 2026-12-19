import React from 'react';
import { CheckpointItem } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { formatLocalEta } from '@/utils/formatters';

interface TimelineProps {
  checkpoints: CheckpointItem[];
  selectedCheckpointId: string | null;
  onSelectCheckpoint: (id: string) => void;
}

export const Timeline: React.FC<TimelineProps> = ({
  checkpoints,
  selectedCheckpointId,
  onSelectCheckpoint,
}) => {
  return (
    <div
      className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      aria-label="Route Checkpoint Weather Timeline"
    >
      <h3 className="mb-3 text-sm font-bold text-slate-900 dark:text-slate-100">
        Corridor Weather Timeline ({checkpoints.length} checkpoints)
      </h3>
      <div className="flex gap-3 overflow-x-auto pb-2" role="list">
        {checkpoints.map((cp) => {
          const isSelected = cp.id === selectedCheckpointId;
          return (
            <button
              key={cp.id}
              type="button"
              role="listitem"
              onClick={() => onSelectCheckpoint(cp.id)}
              aria-current={isSelected ? 'step' : undefined}
              className={`min-w-[170px] shrink-0 rounded-xl border p-3 text-left transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-500 ${
                isSelected
                  ? 'border-sky-500 bg-sky-50 dark:border-sky-400 dark:bg-sky-950/40'
                  : 'border-slate-200 bg-slate-50/60 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/40'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-slate-900 dark:text-slate-100">
                  Mi {cp.distance_from_origin_miles.toFixed(0)}
                </span>
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: cp.risk.color_hex }}
                  aria-hidden="true"
                />
              </div>
              <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                {formatLocalEta(cp.eta_local_iso)}
              </p>
              <div className="mt-2">
                <RiskBadge level={cp.risk.risk_level} size="sm" />
              </div>
              {cp.weather && (
                <p className="mt-2 text-[11px] text-slate-600 dark:text-slate-300">
                  {cp.weather.wind_speed_mph.toFixed(0)} mph • {cp.weather.temperature_f.toFixed(0)}°F
                </p>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
};
