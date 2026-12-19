import { RiskLevel } from '@/types/routing';

export function formatDuration(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  return `${hrs}h ${mins}m`;
}

export function formatMiles(miles: number): string {
  return `${miles.toFixed(1)} mi`;
}

export function formatLocalEta(isoString: string, timeZone?: string): string {
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return isoString;
  const options: Intl.DateTimeFormatOptions = {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZoneName: 'short',
  };
  if (timeZone) {
    try {
      return dt.toLocaleString(undefined, { ...options, timeZone });
    } catch {
      // Fallback if timezone identifier is invalid
    }
  }
  return dt.toLocaleString(undefined, options);
}

export const RISK_BADGE_STYLES: Record<
  RiskLevel,
  { bg: string; text: string; border: string; hex: string }
> = {
  Low: {
    bg: 'bg-emerald-100 dark:bg-emerald-950/60',
    text: 'text-emerald-800 dark:text-emerald-300',
    border: 'border-emerald-300 dark:border-emerald-700',
    hex: '#16A34A',
  },
  Moderate: {
    bg: 'bg-amber-100 dark:bg-amber-950/60',
    text: 'text-amber-800 dark:text-amber-300',
    border: 'border-amber-300 dark:border-amber-700',
    hex: '#EAB308',
  },
  High: {
    bg: 'bg-orange-100 dark:bg-orange-950/60',
    text: 'text-orange-800 dark:text-orange-300',
    border: 'border-orange-300 dark:border-orange-700',
    hex: '#F97316',
  },
  Severe: {
    bg: 'bg-red-100 dark:bg-red-950/60',
    text: 'text-red-800 dark:text-red-300',
    border: 'border-red-300 dark:border-red-700',
    hex: '#DC2626',
  },
  'No Travel': {
    bg: 'bg-rose-950 text-rose-100 dark:bg-rose-950',
    text: 'text-rose-100',
    border: 'border-rose-700',
    hex: '#7F1D1D',
  },
};

export function getDefaultDepartureLocalInput(): string {
  const dt = new Date(Date.now() + 60 * 60 * 1000);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(
    dt.getHours()
  )}:${pad(dt.getMinutes())}`;
}
