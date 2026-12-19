import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { useDebounce } from '@/hooks/useDebounce';
import { useTripsQuery } from '@/hooks/useRouteQueries';
import { routingApi } from '@/services/apiClient';
import { useRoutingStore } from '@/store/useRoutingStore';
import { TripResponse } from '@/types/routing';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { TableSkeleton } from '@/components/ui/LoadingSkeletons';
import { formatLocalEta } from '@/utils/formatters';

export const TripsHistoryPage: React.FC = () => {
  const navigate = useNavigate();
  const setActiveTrip = useRoutingStore((s) => s.setActiveTrip);

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const debouncedSearch = useDebounce(search, 300);

  const tripsQuery = useTripsQuery({
    page,
    page_size: 15,
    search: debouncedSearch || undefined,
    risk_level: riskFilter || undefined,
  });

  const handleOpenTrip = async (tripId: string) => {
    const data = (await routingApi.getTripOrRoute(tripId)) as TripResponse;
    setActiveTrip(data);
    navigate('/');
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-extrabold text-slate-900 dark:text-slate-100">
          Evaluated Trip History
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Review previous corridor weather evaluations, recommended routes, and cargo load limits.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-4 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="w-full sm:w-72">
          <Input
            label="Search Origin / Destination"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            leftIcon={<Search className="h-4 w-4" />}
            placeholder="Denver, Cheyenne..."
          />
        </div>
        <div>
          <label
            htmlFor="history-risk-filter"
            className="block text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300 mb-1.5"
          >
            Peak Risk
          </label>
          <select
            id="history-risk-filter"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Risk Levels</option>
            <option value="Low">Low</option>
            <option value="Moderate">Moderate</option>
            <option value="High">High</option>
            <option value="Severe">Severe</option>
            <option value="No Travel">No Travel</option>
          </select>
        </div>
      </div>

      {tripsQuery.isLoading ? (
        <TableSkeleton rows={6} />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Corridor</th>
                  <th className="px-4 py-3">Departure</th>
                  <th className="px-4 py-3">Load</th>
                  <th className="px-4 py-3">Interval</th>
                  <th className="px-4 py-3">Recommended</th>
                  <th className="px-4 py-3">Peak Risk</th>
                  <th className="px-4 py-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {tripsQuery.data?.results.map((trip) => (
                  <tr key={trip.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-semibold text-slate-900 dark:text-slate-100">
                      {trip.origin_query} → {trip.destination_query}
                    </td>
                    <td className="px-4 py-3">{formatLocalEta(trip.departure_time_utc)}</td>
                    <td className="px-4 py-3">{trip.load_weight_lbs.toLocaleString()} lbs</td>
                    <td className="px-4 py-3">{trip.checkpoint_interval_miles} mi</td>
                    <td className="px-4 py-3">{trip.recommended_route_name || '—'}</td>
                    <td className="px-4 py-3">
                      {trip.max_risk_level ? <RiskBadge level={trip.max_risk_level} size="sm" /> : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <Button size="sm" variant="outline" onClick={() => handleOpenTrip(trip.id)}>
                        Inspect Map
                      </Button>
                    </td>
                  </tr>
                ))}
                {tripsQuery.data?.results.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      No matching trips found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
export default TripsHistoryPage;
