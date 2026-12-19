import React, { useEffect } from 'react';
import { Flame, Pause, Play } from 'lucide-react';
import { Button } from '@/components/ui/Button';

interface ForecastSliderProps {
  hourOffset: number;
  onChangeHour: (hour: number) => void;
  startTimeIso?: string;
  showHeatmap: boolean;
  onToggleHeatmap: (show: boolean) => void;
  isPlaying: boolean;
  onTogglePlay: (playing: boolean) => void;
  isLoading?: boolean;
}

export const ForecastSlider: React.FC<ForecastSliderProps> = ({
  hourOffset,
  onChangeHour,
  startTimeIso,
  showHeatmap,
  onToggleHeatmap,
  isPlaying,
  onTogglePlay,
  isLoading = false,
}) => {
  useEffect(() => {
    if (!isPlaying || isLoading) return;
    const timer = setInterval(() => {
      onChangeHour((hourOffset + 1) % 48);
    }, 850);
    return () => clearInterval(timer);
  }, [isPlaying, isLoading, hourOffset, onChangeHour]);

  const targetTimestamp = startTimeIso
    ? new Date(new Date(startTimeIso).getTime() + hourOffset * 3600 * 1000).toLocaleString(undefined, {
        weekday: 'short',
        hour: '2-digit',
        minute: '2-digit',
      })
    : `+${hourOffset}h`;

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
            48-Hour Weather Heatmap Forecast
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Forecast Frame: <span className="font-semibold text-sky-600 dark:text-sky-400">+{hourOffset}h</span> ({targetTimestamp})
            {isLoading && <span className="ml-2 text-amber-600">Loading 48h frames...</span>}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant={showHeatmap ? 'primary' : 'outline'}
            onClick={() => onToggleHeatmap(!showHeatmap)}
            leftIcon={<Flame className="h-3.5 w-3.5" />}
            aria-pressed={showHeatmap}
          >
            {showHeatmap ? 'Hide Heatmap' : 'Show Heatmap'}
          </Button>
          <Button
            size="sm"
            variant={isPlaying ? 'primary' : 'outline'}
            onClick={() => {
              const next = !isPlaying;
              if (next && !showHeatmap) {
                onToggleHeatmap(true);
              }
              onTogglePlay(next);
            }}
            leftIcon={isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            aria-label={isPlaying ? 'Pause 48-hour forecast animation' : 'Play 48-hour forecast animation'}
          >
            {isPlaying ? 'Pause' : 'Animate'}
          </Button>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-3">
        <span className="text-xs font-semibold text-slate-500">0h</span>
        <input
          type="range"
          min={0}
          max={47}
          step={1}
          value={hourOffset}
          onChange={(e) => onChangeHour(Number(e.target.value))}
          aria-label="48-hour weather forecast slider"
          className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-slate-200 accent-sky-600 dark:bg-slate-800"
        />
        <span className="text-xs font-semibold text-slate-500">47h</span>
      </div>
    </div>
  );
};
