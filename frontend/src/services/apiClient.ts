import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import { useAuthStore } from '@/store/useRoutingStore';
import {
  AuditLogEntry,
  AuthResponse,
  DepartureWindowsResponse,
  GeocodeSuggestion,
  HeatmapResponse,
  PlanRoutePayload,
  RouteItem,
  SafeStopsResponse,
  TripResponse,
  TripSummaryItem,
} from '@/types/routing';

export function resolveApiBaseUrl(raw?: string, isProd = import.meta.env.PROD): string {
  const trimmed = (raw ?? '').trim().replace(/\/+$/, '');
  if (!trimmed) {
    if (isProd) {
      throw new Error('VITE_API_BASE_URL must be configured in production.');
    }
    return 'http://localhost:8000';
  }
  if (trimmed.startsWith('/')) {
    throw new Error(`Invalid VITE_API_BASE_URL "${trimmed}": relative paths are not allowed.`);
  }
  const withScheme = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  let parsed: URL;
  try {
    parsed = new URL(withScheme);
  } catch {
    throw new Error(`Invalid VITE_API_BASE_URL "${trimmed}".`);
  }
  if (!['http:', 'https:'].includes(parsed.protocol) || !parsed.hostname) {
    throw new Error(`Invalid VITE_API_BASE_URL "${trimmed}".`);
  }
  return parsed.origin + (parsed.pathname === '/' ? '' : parsed.pathname.replace(/\/+$/, ''));
}

const API_BASE_URL = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60_000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = useAuthStore.getState().accessToken;
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    if (error.response?.status === 401 && originalRequest && !originalRequest._retry) {
      originalRequest._retry = true;
      const refreshToken = useAuthStore.getState().refreshToken;
      if (!refreshToken) {
        useAuthStore.getState().clearSession();
        return Promise.reject(error);
      }

      if (!refreshPromise) {
        refreshPromise = axios
          .post<{ access: string; refresh: string }>(`${API_BASE_URL}/refresh-token`, {
            refresh: refreshToken,
          })
          .then((res) => {
            useAuthStore.getState().setTokens(res.data.access, res.data.refresh);
            return res.data.access;
          })
          .catch(() => {
            useAuthStore.getState().clearSession();
            return null;
          })
          .finally(() => {
            refreshPromise = null;
          });
      }

      const newAccess = await refreshPromise;
      if (newAccess && originalRequest.headers) {
        originalRequest.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(originalRequest);
      }
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  login: async (username: string, password: string): Promise<AuthResponse> => {
    const { data } = await apiClient.post<AuthResponse>('/auth/login', { username, password });
    return data;
  },
  register: async (payload: {
    username: string;
    email: string;
    password: string;
    fleet_unit_number?: string;
  }): Promise<AuthResponse> => {
    const { data } = await apiClient.post<AuthResponse>('/auth/register', payload);
    return data;
  },
  logout: async (refresh: string): Promise<void> => {
    await apiClient.post('/auth/logout', { refresh });
  },
};

export const routingApi = {
  planRoutes: async (payload: PlanRoutePayload, idempotencyKey?: string): Promise<TripResponse> => {
    const { data } = await apiClient.post<TripResponse>('/routes', payload, {
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    });
    return data;
  },
  evaluateDepartureWindows: async (payload: PlanRoutePayload): Promise<DepartureWindowsResponse> => {
    const { data } = await apiClient.post<DepartureWindowsResponse>(
      '/routes/departure-windows',
      payload
    );
    return data;
  },
  listTrips: async (params: {
    page?: number;
    page_size?: number;
    risk_level?: string;
    search?: string;
  }): Promise<{ count: number; page: number; page_size: number; results: TripSummaryItem[] }> => {
    const { data } = await apiClient.get('/routes', { params });
    return data;
  },
  getTripOrRoute: async (id: string): Promise<TripResponse | RouteItem> => {
    const { data } = await apiClient.get(`/route/${id}`);
    return data;
  },
  getHeatmap48h: async (params: {
    sw_lat: number;
    sw_lon: number;
    ne_lat: number;
    ne_lon: number;
    hours?: number;
  }): Promise<HeatmapResponse> => {
    const { data } = await apiClient.get<HeatmapResponse>('/weather', {
      params: { mode: 'heatmap', ...params },
    });
    return data;
  },
  getHealth: async (): Promise<{
    status: string;
    timestamp_utc: string;
    checks: Record<string, unknown>;
  }> => {
    const { data } = await apiClient.get('/health');
    return data;
  },
  getAuditLogs: async (page = 1): Promise<{ count: number; results: AuditLogEntry[] }> => {
    const { data } = await apiClient.get('/api/v1/audit-logs', { params: { page } });
    return data;
  },
  getSafeStops: async (lat: number, lon: number): Promise<SafeStopsResponse> => {
    const { data } = await apiClient.get<SafeStopsResponse>('/safe-stops', {
      params: { lat, lon },
    });
    return data;
  },
  autocompleteLocations: async (
    q: string,
    bias?: { lat: number; lon: number } | null
  ): Promise<GeocodeSuggestion[]> => {
    const { data } = await apiClient.get<{ suggestions: GeocodeSuggestion[] }>(
      '/geocode/autocomplete',
      { params: { q, ...(bias ? { lat: bias.lat, lon: bias.lon } : {}) } }
    );
    return data.suggestions ?? [];
  },
};
