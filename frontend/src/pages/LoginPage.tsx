import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Truck, User as UserIcon } from 'lucide-react';
import { apiConfig, ApiConfigurationError, authApi } from '@/services/apiClient';
import { useAuthStore } from '@/store/useRoutingStore';
import { useToastStore } from '@/store/useToastStore';
import { Input } from '@/components/ui/Input';
import { Button } from '@/components/ui/Button';

function extractAuthErrorMessage(err: unknown, mode: 'login' | 'register'): string {
  if (err instanceof ApiConfigurationError) {
    return err.message;
  }

  const axiosErr = err as {
    code?: string;
    message?: string;
    response?: {
      status?: number;
      data?: {
        error?: {
          message?: string;
          details?: Record<string, string[] | string>;
        };
      };
    };
  };

  if (!axiosErr?.response) {
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      return 'You appear to be offline. Check your internet connection and try again.';
    }
    if (axiosErr?.code === 'ECONNABORTED' || /timeout/i.test(axiosErr?.message ?? '')) {
      return `Authentication request timed out waiting for ${apiConfig.baseUrl || 'the backend server'}. Please try again.`;
    }
    const target = apiConfig.baseUrl || 'the configured backend URL';
    const origin = typeof window !== 'undefined' ? window.location.origin : 'this frontend origin';
    return (
      `Network or CORS error: unable to reach ${target}. ` +
      `Verify VITE_API_BASE_URL and ensure the backend CORS settings allow ${origin}.`
    );
  }

  const { status, data } = axiosErr.response;
  const details = data?.error?.details;
  if (status === 400 && details && typeof details === 'object') {
    const messages = Object.entries(details)
      .flatMap(([field, val]) => {
        const list = Array.isArray(val) ? val : [String(val)];
        return list.map((m) => (field === 'non_field_errors' ? m : `${field}: ${m}`));
      })
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join(' ');
    }
  }

  const serverMessage = data?.error?.message;
  if (status === 401) {
    return serverMessage || 'Invalid username or password.';
  }
  if (status === 403) {
    return serverMessage || 'Request forbidden (403). Verify CSRF/CORS origin settings.';
  }
  if (status === 404) {
    return 'Authentication endpoint not found (404). Check VITE_API_BASE_URL.';
  }
  if (status === 405) {
    return 'Method Not Allowed (405). Ensure VITE_API_BASE_URL starts with https:// and points to the backend.';
  }
  if (status === 429) {
    return 'Too many authentication attempts. Please wait a minute and try again.';
  }
  if (status && status >= 500) {
    return 'Server error during authentication. Check backend logs and database migrations.';
  }

  return (
    serverMessage ||
    (mode === 'register'
      ? 'Driver registration failed. Please check your details.'
      : 'Authentication failed. Check credentials and try again.')
  );
}

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const addToast = useToastStore((s) => s.addToast);

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fleetUnit, setFleetUnit] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await authApi.login(username, password)
          : await authApi.register({ username, email, password, fleet_unit_number: fleetUnit });

      setSession(res.access, res.refresh, res.user);
      addToast({
        type: 'success',
        title: mode === 'login' ? 'Signed in' : 'Driver Account Created',
        message: `Welcome, ${res.user.username} (${res.user.role}).`,
      });
      navigate('/');
    } catch (err: unknown) {
      setErrorMsg(extractAuthErrorMessage(err, mode));
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async (demoUser: string, demoPass: string) => {
    setMode('login');
    setUsername(demoUser);
    setPassword(demoPass);
    setErrorMsg('');
    setLoading(true);
    try {
      const res = await authApi.login(demoUser, demoPass);
      setSession(res.access, res.refresh, res.user);
      addToast({
        type: 'success',
        title: 'Demo Session Active',
        message: `Signed in as ${res.user.username} (${res.user.role}).`,
      });
      navigate('/');
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { error?: { message?: string } } } })?.response?.data?.error
          ?.message || 'Demo login failed. Ensure seed_data has been run.';
      setErrorMsg(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f8f9fa] px-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-[#dadce0] bg-white p-8 shadow-lg dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#1a73e8] text-white shadow-sm">
            <Truck className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-extrabold text-[#202124] dark:text-slate-100">
              Weather-Aware Truck Routing
            </h1>
            <p className="text-xs text-[#5f6368] dark:text-slate-400">
              Fleet Safety & Corridor Weather Intelligence
            </p>
          </div>
        </div>

        <div className="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
          <button
            type="button"
            onClick={() => setMode('login')}
            className={`rounded-lg py-1.5 text-xs font-semibold transition-colors ${
              mode === 'login'
                ? 'bg-white text-slate-900 shadow dark:bg-slate-900 dark:text-slate-100'
                : 'text-slate-500'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode('register')}
            className={`rounded-lg py-1.5 text-xs font-semibold transition-colors ${
              mode === 'register'
                ? 'bg-white text-slate-900 shadow dark:bg-slate-900 dark:text-slate-100'
                : 'text-slate-500'
            }`}
          >
            Driver Registration
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            leftIcon={<UserIcon className="h-4 w-4" />}
            placeholder="dispatcher or driver1"
          />

          {mode === 'register' && (
            <>
              <Input
                label="Email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="driver@logistics.io"
              />
              <Input
                label="Fleet Unit Number"
                value={fleetUnit}
                onChange={(e) => setFleetUnit(e.target.value)}
                placeholder="TRK-4820"
              />
            </>
          )}

          <Input
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={mode === 'register' ? 10 : 1}
            leftIcon={<Lock className="h-4 w-4" />}
            hint={mode === 'register' ? 'Minimum 10 characters with mixed characters.' : undefined}
          />

          {errorMsg && (
            <p role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs font-medium text-red-700 dark:bg-red-950/50 dark:text-red-300">
              {errorMsg}
            </p>
          )}

          <Button type="submit" className="w-full" isLoading={loading}>
            {mode === 'login' ? 'Sign In to Dispatch Portal' : 'Create Driver Account'}
          </Button>
        </form>

        {mode === 'login' && (import.meta.env.DEV || import.meta.env.VITE_ENABLE_DEMO_LOGIN === 'true') && (
          <div className="mt-6 border-t border-[#dadce0] pt-4 dark:border-slate-800">
            <p className="mb-2 text-center text-[11px] font-semibold uppercase tracking-wider text-[#5f6368] dark:text-slate-400">
              Quick Demo Access (Seeded Roles)
            </p>
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin('driver1', 'DriverPass!2026#')}
                className="rounded-lg border border-[#dadce0] bg-white px-2 py-1.5 text-xs font-semibold text-[#202124] transition-colors hover:bg-[#f1f3f4] disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                Driver
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin('dispatcher', 'DispatchPass!2026#')}
                className="rounded-lg border border-[#dadce0] bg-white px-2 py-1.5 text-xs font-semibold text-[#1a73e8] transition-colors hover:bg-[#e8f0fe] disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-sky-300"
              >
                Dispatcher
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDemoLogin('admin', 'AdminPass!2026#')}
                className="rounded-lg border border-[#dadce0] bg-white px-2 py-1.5 text-xs font-semibold text-[#202124] transition-colors hover:bg-[#f1f3f4] disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                Admin
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
export default LoginPage;
