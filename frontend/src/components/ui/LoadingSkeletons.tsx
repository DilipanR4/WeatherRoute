import React from 'react';

export const RoutePlannerSkeleton: React.FC = () => (
  <div className="space-y-4 animate-pulse" aria-busy="true" aria-label="Loading route analysis">
    <div className="h-28 rounded-2xl bg-slate-200 dark:bg-slate-800" />
    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-44 rounded-2xl bg-slate-200 dark:bg-slate-800" />
      ))}
    </div>
    <div className="h-96 rounded-2xl bg-slate-200 dark:bg-slate-800" />
  </div>
);

export const TableSkeleton: React.FC<{ rows?: number }> = ({ rows = 5 }) => (
  <div className="space-y-2 animate-pulse" aria-busy="true">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-11 rounded-lg bg-slate-200 dark:bg-slate-800" />
    ))}
  </div>
);
