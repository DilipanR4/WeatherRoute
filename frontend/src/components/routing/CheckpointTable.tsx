import React, { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { CheckpointItem, RiskLevel } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { Button } from '@/components/ui/Button';
import { formatLocalEta } from '@/utils/formatters';

interface CheckpointTableProps {
  checkpoints: CheckpointItem[];
  selectedCheckpointId: string | null;
  onSelectCheckpoint: (id: string) => void;
}

const PAGE_SIZE = 15;

export const CheckpointTable: React.FC<CheckpointTableProps> = ({
  checkpoints,
  selectedCheckpointId,
  onSelectCheckpoint,
}) => {
  const [page, setPage] = useState(1);
  const [riskFilter, setRiskFilter] = useState<string>('ALL');

  const filtered = useMemo(() => {
    if (riskFilter === 'ALL') return checkpoints;
    return checkpoints.filter((cp) => cp.risk.risk_level === (riskFilter as RiskLevel));
  }, [checkpoints, riskFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const slice = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
          Checkpoint Risk & ETA Matrix ({filtered.length})
        </h3>
        <div className="flex items-center gap-2">
          <label htmlFor="checkpoint-risk-filter" className="text-xs font-medium text-slate-500">
            Filter Risk:
          </label>
          <select
            id="checkpoint-risk-filter"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="ALL">All Levels</option>
            <option value="Low">Low</option>
            <option value="Moderate">Moderate</option>
            <option value="High">High</option>
            <option value="Severe">Severe</option>
            <option value="No Travel">No Travel</option>
          </select>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th className="px-4 py-2.5">Milepost</th>
              <th className="px-4 py-2.5">Local ETA</th>
              <th className="px-4 py-2.5">Conditions</th>
              <th className="px-4 py-2.5">Wind</th>
              <th className="px-4 py-2.5">Rain / Snow</th>
              <th className="px-4 py-2.5">Risk</th>
              <th className="px-4 py-2.5">Load / Safety Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {slice.map((cp) => {
              const selected = cp.id === selectedCheckpointId;
              return (
                <tr
                  key={cp.id}
                  onClick={() => onSelectCheckpoint(cp.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectCheckpoint(cp.id);
                    }
                  }}
                  tabIndex={0}
                  className={`cursor-pointer transition-colors hover:bg-slate-50 focus:outline-none focus:bg-sky-50 dark:hover:bg-slate-800/50 dark:focus:bg-sky-950/30 ${
                    selected ? 'bg-sky-50/70 dark:bg-sky-950/30' : ''
                  }`}
                >
                  <td className="px-4 py-2.5 font-semibold text-slate-900 dark:text-slate-100">
                    {cp.distance_from_origin_miles.toFixed(1)} mi
                  </td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-slate-600 dark:text-slate-300">
                    {formatLocalEta(cp.eta_local_iso)}
                    <span className="ml-1 text-[10px] text-slate-400">({cp.timezone_name})</span>
                  </td>
                  <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">
                    {cp.weather ? `${cp.weather.temperature_f.toFixed(0)}°F • ${cp.weather.condition_label}` : '—'}
                  </td>
                  <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-300">
                    {cp.weather ? `${cp.weather.wind_speed_mph.toFixed(1)} mph` : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">
                    {cp.weather
                      ? `${cp.weather.rain_in_hr.toFixed(2)}" / ${cp.weather.snow_in_hr.toFixed(2)}"`
                      : '—'}
                  </td>
                  <td className="px-4 py-2.5">
                    <RiskBadge level={cp.risk.risk_level} score={cp.risk.risk_score} size="sm" />
                  </td>
                  <td className="px-4 py-2.5 max-w-xs truncate text-slate-500 dark:text-slate-400">
                    {cp.risk.load_rule_triggered || cp.risk.reasons.join('; ')}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-2.5 text-xs dark:border-slate-800">
          <span className="text-slate-500">
            Page {safePage} of {totalPages}
          </span>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
            >
              Prev
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              leftIcon={<ChevronRight className="h-3.5 w-3.5" />}
            >
              Next
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
