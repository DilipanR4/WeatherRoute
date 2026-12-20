import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ThemeProvider } from '@/contexts/ThemeContext';
import { ErrorBoundary } from '@/components/ui/ErrorBoundary';
import { ToastNotifications } from '@/components/ui/ToastNotifications';
import { RoutePlannerSkeleton } from '@/components/ui/LoadingSkeletons';
import { MainLayout } from '@/layouts/MainLayout';
import { apiConfig } from '@/services/apiClient';
import { useAuthStore } from '@/store/useRoutingStore';

const LoginPage = lazy(() => import('@/pages/LoginPage'));
const RoutePlannerPage = lazy(() => import('@/pages/RoutePlannerPage'));
const TripsHistoryPage = lazy(() => import('@/pages/TripsHistoryPage'));
const SystemHealthPage = lazy(() => import('@/pages/SystemHealthPage'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const accessToken = useAuthStore((s) => s.accessToken);
  if (!accessToken) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            {!apiConfig.isValid && apiConfig.error && (
              <div
                role="alert"
                className="border-b border-amber-300 bg-amber-50 px-4 py-3 text-center text-sm font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200"
              >
                <span className="font-semibold">Configuration Warning: </span>
                {apiConfig.error}
              </div>
            )}
            <ToastNotifications />
            <Suspense
              fallback={
                <div className="mx-auto max-w-7xl p-6">
                  <RoutePlannerSkeleton />
                </div>
              }
            >
              <Routes>
                <Route path="/login" element={<LoginPage />} />
                <Route
                  path="/"
                  element={
                    <ProtectedRoute>
                      <MainLayout />
                    </ProtectedRoute>
                  }
                >
                  <Route index element={<RoutePlannerPage />} />
                  <Route path="history" element={<TripsHistoryPage />} />
                  <Route path="health" element={<SystemHealthPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </BrowserRouter>
        </QueryClientProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
};

export default App;
