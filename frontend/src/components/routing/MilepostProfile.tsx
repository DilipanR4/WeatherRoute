import React, { useMemo, useState } from 'react';
import { Sliders, Wind } from 'lucide-react';
import { CheckpointItem, RiskLevel } from '@/types/routing';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { simulateCheckpointRisk } from '@/utils/exportDispatch';

interface MilepostProfileProps {
  checkpoints: CheckpointItem[];
  plannedLoadWeightLbs: number;
  selectedCheckpointId: string | null;
  onSelectCheckpoint: (id: string) => void;
}

export const MilepostProfile: React.FC<MilepostProfileProps> = ({
  checkpoints,
  plannedLoadWeightLbs,
  selectedCheckpointId,
  onSelectCheckpoint,
}) => {
  const [simWeight, setSimWeight] = useState(plannedLoadWeightLbs);

  const simulated = useMemo(
    () =>
      checkpoints.map((cp) => ({
        cp,
        sim: simulateCheckpointRisk(cp, simWeight),
      })),
    [checkpoints, simWeight]
  );

  const maxWind = useMemo(
    () => Math.max(10, ...checkpoints.map((c) => c.weather?.wind_speed_mph ?? 0)),
    [checkpoints]
  );

  const simCounts = useMemo(() => {
    const counts: Record<RiskLevel, number> = {
      Low: 0,
      Moderate: 0,
      High: 0,
      Severe: 0,
      'No Travel': 0,
    };
    simulated.forEach((s) => {
      counts[s.sim.level] += 1;
    });
    return counts;
  }, [simulated]);

  const isModified = Math.abs(simWeight - plannedLoadWeightLbs) >= 500;

  return (
    <section
      aria-label="Milepost Weather Profile and What-If Load Simulator"
      className="rounded-2xl border border-[#dadce0] bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#202124] dark:text-slate-100">
            <Wind className="h-4 w-4 text-[#1a73e8]" aria-hidden="true" />
            Corridor Milepost Profile &amp; What-If Load Simulator
          </h3>
          <p className="text-xs text-[#5f6368] dark:text-slate-400">
            Click any milepost bar to inspect on the map. Drag the weight slider to test load rules live.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {simCounts['No Travel'] > 0 && (
            <RiskBadge level="No Travel" size="sm" />
          )}
          {simCounts.Severe > 0 && <RiskBadge level="Severe" size="sm" />}
          <span className="rounded-full bg-[#f1f3f4] px-2.5 py-0.5 font-medium text-[#202124] dark:bg-slate-800 dark:text-slate-200">
            {checkpoints.length} checkpoints
          </span>
        </div>
      </div>

      {/* What-If Weight Slider */}
      <div className="mt-4 rounded-xl border border-[#e8eaed] bg-[#f8f9fa] p-3 dark:border-slate-800 dark:bg-slate-950/60">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <label
            htmlFor="whatif-weight-slider"
            className="flex items-center gap-1.5 font-semibold text-[#202124] dark:text-slate-200"
          >
            <Sliders className="h-3.5 w-3.5 text-[#1a73e8]" />
            Simulated Cargo Weight: <span className="text-[#1a73e8]">{simWeight.toLocaleString()} lbs</span>
          </label>
          {isModified && (
            <button
              type="button"
              onClick={() => setSimWeight(plannedLoadWeightLbs)}
              className="font-semibold text-[#1a73e8] hover:underline"
            >
              Reset to {plannedLoadWeightLbs.toLocaleString()} lbs
            </button>
          )}
        </div>
        <input
          id="whatif-weight-slider"
          type="range"
          min={5000}
          max={80000}
          step={1000}
          value={simWeight}
          onChange={(e) => setSimWeight(Number(e.target.value))}
          className="mt-2 w-full accent-[#1a73e8]"
        />
        <div className="mt-1 flex justify-between text-[10px] text-[#5f6368] dark:text-slate-400">
          <span>5,000 lbs (Empty/Light)</span>
          <span>30,000 lbs</span>
          <span>40,000 lbs</span>
          <span>80,000 lbs (Max GVWR)</span>
        </div>
      </div>

      {/* Milepost Bars */}
      <div className="mt-4 flex items-end gap-1.5 overflow-x-auto pb-2" role="list">
        {simulated.map(({ cp, sim }) => {
          const isSelected = cp.id === selectedCheckpointId;
          const windSpeed = cp.weather?.wind_speed_mph ?? 0;
          const heightPct = Math.max(18, Math.round((windSpeed / maxWind) * 100));
          return (
            <button
              key={cp.id}
              type="button"
              onClick={() => onSelectCheckpoint(cp.id)}
              title={`Mile ${cp.distance_from_origin_miles.toFixed(0)} | ${sim.level} | Wind ${windSpeed.toFixed(0)} mph${sim.rule ? ` | ${sim.rule}` : ''}`}
              className={`group flex min-w-[34px] flex-1 flex-col items-center gap-1 rounded-lg p-1 transition-all ${
                isSelected
                  ? 'bg-[#e8f0fe] ring-2 ring-[#1a73e8] dark:bg-sky-950/50'
                  : 'hover:bg-[#f1f3f4] dark:hover:bg-slate-800/70'
              }`}
            >
              <span className="text-[10px] font-semibold text-[#5f6368] dark:text-slate-400">
                {windSpeed.toFixed(0)} mph
              </span>
              <div className="flex h-14 w-full items-end justify-center">
                <div
                  className="w-5 rounded-t-md transition-all group-hover:opacity-90"
                  style={{
                    height: `${heightPct}%`,
                    backgroundColor: sim.color,
                  }}
                />
              </div>
              <span className="text-[10px] font-medium text-[#202124] dark:text-slate-300">
                {cp.distance_from_origin_miles.toFixed(0)}m
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
};
