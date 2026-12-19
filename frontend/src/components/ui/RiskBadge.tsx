import React from 'react';
import { clsx } from 'clsx';
import { AlertOctagon, AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react';
import { RiskLevel } from '@/types/routing';
import { RISK_BADGE_STYLES } from '@/utils/formatters';

interface RiskBadgeProps {
  level: RiskLevel;
  score?: number;
  size?: 'sm' | 'md';
}

export const RiskBadge: React.FC<RiskBadgeProps> = ({ level, score, size = 'md' }) => {
  const style = RISK_BADGE_STYLES[level] || RISK_BADGE_STYLES.Low;
  const Icon =
    level === 'Low'
      ? CheckCircle2
      : level === 'Moderate'
        ? AlertTriangle
        : level === 'No Travel'
          ? AlertOctagon
          : ShieldAlert;

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full border font-semibold',
        style.bg,
        style.text,
        style.border,
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-xs'
      )}
      aria-label={`Risk level ${level}${score !== undefined ? `, score ${score}` : ''}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{level}</span>
      {score !== undefined && <span className="opacity-80">({score.toFixed(0)})</span>}
    </span>
  );
};
