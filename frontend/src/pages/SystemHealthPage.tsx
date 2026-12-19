import React, { useState } from 'react';
import { Activity, Shield } from 'lucide-react';
import { useAuditLogsQuery, useHealthQuery } from '@/hooks/useRouteQueries';
import { useAuthStore } from '@/store/useRoutingStore';
import { TableSkeleton } from '@/components/ui/LoadingSkeletons';
import { formatLocalEta } from '@/utils/formatters';

export const SystemHealthPage: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const canViewAudit = user?.role === 'Admin' || user?.role === 'Dispatcher';
  const [auditPage] = useState(1);

  const healthQuery = useHealthQuery();
  const auditQuery = useAuditLogsQuery(auditPage, canViewAudit);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-slate-900 dark:text-slate-100">
          Observability & Security Audit
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Live infrastructure health checks, circuit breaker states, and role-gated security audit trail.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-2.5">
          <Activity className="h-5 w-5 text-sky-600" aria-hidden="true" />
          <h2 className="text-base font-bold">Backend Service Health</h2>
          <span
            className={`ml-auto rounded-full px-3 py-0.5 text-xs font-bold uppercase ${
              healthQuery.data?.status === 'healthy'
                ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                : 'bg-red-100 text-red-800'
            }`}
          >
            {healthQuery.data?.status || 'Checking...'}
          </span>
        </div>
        <pre className="mt-4 overflow-x-auto rounded-xl bg-slate-950 p-4 text-xs text-emerald-300">
          {JSON.stringify(healthQuery.data ?? {}, null, 2)}
        </pre>
      </div>

      {canViewAudit && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center gap-2">
            <Shield className="h-5 w-5 text-indigo-600" aria-hidden="true" />
            <h2 className="text-base font-bold">Security & Dispatch Audit Log</h2>
          </div>

          {auditQuery.isLoading ? (
            <TableSkeleton rows={5} />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 dark:bg-slate-800/60">
                  <tr>
                    <th className="px-3 py-2">Timestamp</th>
                    <th className="px-3 py-2">Actor</th>
                    <th className="px-3 py-2">Action</th>
                    <th className="px-3 py-2">Resource</th>
                    <th className="px-3 py-2">Correlation ID</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {auditQuery.data?.results.map((entry) => (
                    <tr key={entry.id}>
                      <td className="px-3 py-2">{formatLocalEta(entry.created_at)}</td>
                      <td className="px-3 py-2 font-semibold">{entry.username}</td>
                      <td className="px-3 py-2">{entry.action}</td>
                      <td className="px-3 py-2">
                        {entry.resource_type} ({entry.resource_id.slice(0, 8)})
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px] text-slate-500">
                        {entry.correlation_id}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
export default SystemHealthPage;
