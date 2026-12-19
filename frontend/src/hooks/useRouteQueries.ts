import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { routingApi } from '@/services/apiClient';
import { useRoutingStore } from '@/store/useRoutingStore';
import { useToastStore } from '@/store/useToastStore';
import { PlanRoutePayload } from '@/types/routing';

export function usePlanRoutesMutation() {
  const queryClient = useQueryClient();
  const setActiveTrip = useRoutingStore((s) => s.setActiveTrip);
  const addToast = useToastStore((s) => s.addToast);

  return useMutation({
    mutationFn: ({ payload, idempotencyKey }: { payload: PlanRoutePayload; idempotencyKey?: string }) =>
      routingApi.planRoutes(payload, idempotencyKey),
    onSuccess: (trip) => {
      setActiveTrip(trip);
      queryClient.invalidateQueries({ queryKey: ['trips'] });
      if (trip.recommendation?.has_no_travel_warning) {
        addToast({
          type: 'warning',
          title: 'Severe / No-Travel Advisory',
          message: 'One or more corridors exceed safe wind or precipitation limits for this truck load.',
        });
      } else {
        addToast({
          type: 'success',
          title: 'Routes Evaluated',
          message: '3 alternative routes scored and safest corridor recommended.',
        });
      }
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Unable to compute weather-aware routes. Please verify inputs.';
      addToast({
        type: 'error',
        title: 'Route Planning Failed',
        message: msg,
      });
    },
  });
}

export function useTripsQuery(params: {
  page: number;
  page_size?: number;
  risk_level?: string;
  search?: string;
}) {
  return useQuery({
    queryKey: ['trips', params],
    queryFn: () => routingApi.listTrips(params),
    placeholderData: (prev) => prev,
  });
}

export function useHeatmap48hQuery(
  bounds: { sw_lat: number; sw_lon: number; ne_lat: number; ne_lon: number } | null,
  enabled: boolean
) {
  return useQuery({
    queryKey: ['heatmap-48h', bounds],
    queryFn: () =>
      routingApi.getHeatmap48h({
        ...(bounds as { sw_lat: number; sw_lon: number; ne_lat: number; ne_lon: number }),
        hours: 48,
      }),
    enabled: Boolean(bounds && enabled),
    staleTime: 10 * 60 * 1000,
  });
}

export function useHealthQuery() {
  return useQuery({
    queryKey: ['system-health'],
    queryFn: routingApi.getHealth,
    refetchInterval: 30_000,
  });
}

export function useAuditLogsQuery(page: number, enabled: boolean) {
  return useQuery({
    queryKey: ['audit-logs', page],
    queryFn: () => routingApi.getAuditLogs(page),
    enabled,
  });
}

export function useDepartureWindowsMutation() {
  const addToast = useToastStore((s) => s.addToast);
  return useMutation({
    mutationFn: (payload: PlanRoutePayload) => routingApi.evaluateDepartureWindows(payload),
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Unable to evaluate departure windows.';
      addToast({
        type: 'error',
        title: 'Departure Window Scan Failed',
        message: msg,
      });
    },
  });
}

export function useSafeStopsQuery(lat: number | null, lon: number | null, enabled: boolean) {
  return useQuery({
    queryKey: ['safe-stops', lat, lon],
    queryFn: () => routingApi.getSafeStops(lat as number, lon as number),
    enabled: Boolean(lat !== null && lon !== null && enabled),
    staleTime: 30 * 60 * 1000,
  });
}
