import React, { useEffect, useRef, useState } from 'react';
import { LocateFixed, MapPin, X } from 'lucide-react';
import { useDebounce } from '@/hooks/useDebounce';
import { routingApi } from '@/services/apiClient';
import { CoordinateInput, GeocodeSuggestion } from '@/types/routing';

interface LocationAutocompleteInputProps {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  onSelectCoords: (coords: CoordinateInput | null) => void;
  placeholder?: string;
  leftIcon?: React.ReactNode;
  required?: boolean;
  allowCurrentLocation?: boolean;
  biasCoords?: CoordinateInput | null;
}

export const LocationAutocompleteInput: React.FC<LocationAutocompleteInputProps> = ({
  label,
  value,
  onChangeText,
  onSelectCoords,
  placeholder,
  leftIcon,
  required,
  allowCurrentLocation = false,
  biasCoords = null,
}) => {
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [suggestions, setSuggestions] = useState<GeocodeSuggestion[]>([]);
  const [locating, setLocating] = useState(false);
  const debounced = useDebounce(value, 250);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    if (!focused || debounced.trim().length < 2) {
      setSuggestions([]);
      setActiveIndex(-1);
      return;
    }
    routingApi
      .autocompleteLocations(debounced.trim(), biasCoords)
      .then((items) => {
        if (active) {
          setSuggestions(items);
          setActiveIndex(-1);
          if (items.length > 0 || allowCurrentLocation) {
            setOpen(true);
          }
        }
      })
      .catch(() => {
        if (active) setSuggestions([]);
      });
    return () => {
      active = false;
    };
  }, [debounced, focused, biasCoords, allowCurrentLocation]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
        setFocused(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const selectSuggestion = (item: GeocodeSuggestion) => {
    onChangeText(item.label);
    onSelectCoords({ lat: item.lat, lon: item.lon });
    setOpen(false);
    setFocused(false);
    setActiveIndex(-1);
  };

  const handleUseCurrentLocation = () => {
    if (!navigator.geolocation) return;
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(5));
        const lon = Number(pos.coords.longitude.toFixed(5));
        onChangeText(`Current Location (${lat}, ${lon})`);
        onSelectCoords({ lat, lon });
        setLocating(false);
        setOpen(false);
        setFocused(false);
      },
      () => {
        setLocating(false);
      },
      { timeout: 6000 }
    );
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || suggestions.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
    } else if (e.key === 'Enter' && activeIndex >= 0 && activeIndex < suggestions.length) {
      e.preventDefault();
      selectSuggestion(suggestions[activeIndex]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  const showDropdown = open && (suggestions.length > 0 || allowCurrentLocation);

  return (
    <div ref={containerRef} className="relative">
      <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
        {label}
      </label>
      <div className="relative flex items-center">
        {leftIcon && (
          <span className="pointer-events-none absolute left-3 text-slate-400">{leftIcon}</span>
        )}
        <input
          value={value}
          onFocus={() => {
            setFocused(true);
            if (allowCurrentLocation || suggestions.length > 0) setOpen(true);
          }}
          onChange={(e) => {
            onChangeText(e.target.value);
            onSelectCoords(null);
            setFocused(true);
          }}
          onKeyDown={handleKeyDown}
          required={required}
          placeholder={placeholder}
          autoComplete="off"
          aria-expanded={showDropdown}
          aria-autocomplete="list"
          className={`w-full rounded-xl border border-slate-300 bg-white py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-[#1a73e8] focus:outline-none focus:ring-2 focus:ring-[#1a73e8]/20 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 ${
            leftIcon ? 'pl-9' : 'pl-3'
          } ${value ? 'pr-8' : 'pr-3'}`}
        />
        {value && (
          <button
            type="button"
            aria-label={`Clear ${label}`}
            onClick={() => {
              onChangeText('');
              onSelectCoords(null);
              setSuggestions([]);
              setFocused(true);
            }}
            className="absolute right-2.5 rounded-full p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {showDropdown && (
        <ul
          role="listbox"
          aria-label={`${label} suggestions`}
          className="absolute left-0 right-0 top-full z-50 mt-1 max-h-64 overflow-y-auto rounded-xl border border-[#dadce0] bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-900"
        >
          {allowCurrentLocation && (
            <li>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  handleUseCurrentLocation();
                }}
                className="flex w-full items-center gap-2 border-b border-[#f1f3f4] px-3 py-2 text-left text-xs font-semibold text-[#1a73e8] hover:bg-[#e8f0fe]/60 dark:border-slate-800 dark:hover:bg-slate-800"
              >
                <LocateFixed className="h-3.5 w-3.5 shrink-0" />
                <span>{locating ? 'Detecting GPS location...' : 'Use Current Location'}</span>
              </button>
            </li>
          )}
          {suggestions.map((item, idx) => {
            const parts = item.label.split(',');
            const primary = parts[0]?.trim() || item.label;
            const secondary = parts.slice(1).join(',').trim();
            const isActive = idx === activeIndex;
            return (
              <li key={`${item.lat}-${item.lon}-${idx}`} role="option" aria-selected={isActive}>
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    selectSuggestion(item);
                  }}
                  className={`flex w-full items-start gap-2.5 px-3 py-2 text-left text-xs ${
                    isActive
                      ? 'bg-[#e8f0fe] dark:bg-slate-800'
                      : 'hover:bg-[#f1f3f4] dark:hover:bg-slate-800'
                  }`}
                >
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#1a73e8]" />
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[#202124] dark:text-slate-100">
                      {primary}
                    </p>
                    {secondary && (
                      <p className="truncate text-[11px] text-[#5f6368] dark:text-slate-400">
                        {secondary}
                      </p>
                    )}
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};
