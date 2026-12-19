import { create } from 'zustand';
import { TripResponse, UserProfile } from '@/types/routing';

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: UserProfile | null;
  setSession: (access: string, refresh: string, user: UserProfile) => void;
  setTokens: (access: string, refresh: string) => void;
  clearSession: () => void;
}

const STORAGE_KEY = 'wtr_auth_session';

function loadInitialAuth(): Pick<AuthState, 'accessToken' | 'refreshToken' | 'user'> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { accessToken: null, refreshToken: null, user: null };
    return JSON.parse(raw);
  } catch {
    return { accessToken: null, refreshToken: null, user: null };
  }
}

const initial = loadInitialAuth();

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: initial.accessToken,
  refreshToken: initial.refreshToken,
  user: initial.user,
  setSession: (access, refresh, user) => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ accessToken: access, refreshToken: refresh, user }));
    set({ accessToken: access, refreshToken: refresh, user });
  },
  setTokens: (access, refresh) => {
    set((state) => {
      const updated = { accessToken: access, refreshToken: refresh, user: state.user };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
      return { accessToken: access, refreshToken: refresh };
    });
  },
  clearSession: () => {
    localStorage.removeItem(STORAGE_KEY);
    set({ accessToken: null, refreshToken: null, user: null });
  },
}));

interface RoutingUIState {
  activeTrip: TripResponse | null;
  selectedRouteId: string | null;
  selectedCheckpointId: string | null;
  forecastHourOffset: number;
  showHeatmap: boolean;
  isHeatmapPlaying: boolean;
  setActiveTrip: (trip: TripResponse | null) => void;
  setSelectedRouteId: (routeId: string | null) => void;
  setSelectedCheckpointId: (checkpointId: string | null) => void;
  setForecastHourOffset: (hour: number) => void;
  setShowHeatmap: (show: boolean) => void;
  setIsHeatmapPlaying: (playing: boolean) => void;
}

export const useRoutingStore = create<RoutingUIState>((set) => ({
  activeTrip: null,
  selectedRouteId: null,
  selectedCheckpointId: null,
  forecastHourOffset: 0,
  showHeatmap: true,
  isHeatmapPlaying: false,
  setActiveTrip: (trip) =>
    set({
      activeTrip: trip,
      selectedRouteId: trip?.recommendation?.recommended_route_id ?? trip?.routes[0]?.id ?? null,
      selectedCheckpointId: null,
      forecastHourOffset: 0,
    }),
  setSelectedRouteId: (routeId) => set({ selectedRouteId: routeId, selectedCheckpointId: null }),
  setSelectedCheckpointId: (checkpointId) => set({ selectedCheckpointId: checkpointId }),
  setForecastHourOffset: (hour) => set({ forecastHourOffset: Math.max(0, Math.min(47, hour)) }),
  setShowHeatmap: (show) => set({ showHeatmap: show }),
  setIsHeatmapPlaying: (playing) => set({ isHeatmapPlaying: playing }),
}));
