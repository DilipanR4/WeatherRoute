"""Weather forecast providers: Tomorrow.io, WeatherAPI, OpenWeather, and Open-Meteo."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from domain.entities import Coordinate, HeatmapCell, WeatherForecastPoint
from domain.exceptions import DomainValidationError, ExternalProviderError
from domain.interfaces import WeatherService
from domain.rules.risk_engine import RiskEngine
from services.resilience.http_client import ResilientHttpClient

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


def _parse_iso_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _grid_points(southwest: Coordinate, northeast: Coordinate, steps: int = 4) -> list[Coordinate]:
    lat_min = min(southwest.lat, northeast.lat)
    lat_max = max(southwest.lat, northeast.lat)
    lon_min = min(southwest.lon, northeast.lon)
    lon_max = max(southwest.lon, northeast.lon)

    lat_span = max(0.2, lat_max - lat_min)
    lon_span = max(0.2, lon_max - lon_min)

    coords: list[Coordinate] = []
    for i in range(steps):
        for j in range(steps):
            lat = lat_min + (lat_span * i / max(1, steps - 1))
            lon = lon_min + (lon_span * j / max(1, steps - 1))
            coords.append(Coordinate(lat=round(lat, 3), lon=round(lon, 3)))
    return coords


class BaseBatchWeatherService(WeatherService):
    """Shared concurrent batching and 48h heatmap builder using RiskEngine."""

    def __init__(self, concurrency: int = 10) -> None:
        self._semaphore = asyncio.Semaphore(concurrency)
        self._risk_engine = RiskEngine()

    async def get_batch_forecasts(
        self,
        requests: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherForecastPoint]:
        async def _guarded(coord: Coordinate, ts: datetime) -> WeatherForecastPoint:
            async with self._semaphore:
                return await self.get_forecast_at_time(coord, ts)

        return list(await asyncio.gather(*(_guarded(c, t) for c, t in requests)))

    async def _get_hourly_series(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        hours: int,
    ) -> list[WeatherForecastPoint]:
        """Default hourly series using concurrent point queries (subclasses can optimize in 1 HTTP call)."""
        times = [start_time_utc + timedelta(hours=h) for h in range(hours)]
        return await self.get_batch_forecasts([(coordinate, t) for t in times])

    async def get_48h_heatmap(
        self,
        southwest: Coordinate,
        northeast: Coordinate,
        start_time_utc: datetime,
        hours: int = 48,
    ) -> list[HeatmapCell]:
        grid = _grid_points(southwest, northeast, steps=3)

        async def _fetch_grid_cell(coord: Coordinate) -> list[WeatherForecastPoint]:
            async with self._semaphore:
                return await self._get_hourly_series(coord, start_time_utc, hours)

        series_per_point = await asyncio.gather(*(_fetch_grid_cell(pt) for pt in grid))
        cells: list[HeatmapCell] = []
        for series in series_per_point:
            for pt in series:
                assessment = self._risk_engine.evaluate(
                    wind_speed_mph=pt.wind_speed_mph,
                    rain_in_hr=pt.rain_in_hr,
                    snow_in_hr=pt.snow_in_hr,
                    load_weight_lbs=40_000,
                )
                cells.append(
                    HeatmapCell(
                        lat=pt.coordinate.lat,
                        lon=pt.coordinate.lon,
                        intensity=round(min(1.0, assessment.risk_score / 100.0), 3),
                        wind_speed_mph=pt.wind_speed_mph,
                        rain_in_hr=pt.rain_in_hr,
                        snow_in_hr=pt.snow_in_hr,
                        temperature_f=pt.temperature_f,
                        risk_level=assessment.risk_level,
                        timestamp_utc=pt.forecast_time_utc,
                    )
                )
        return cells


class TomorrowIoWeatherService(BaseBatchWeatherService):
    """Tomorrow.io Timelines v4 API weather adapter."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        super().__init__(concurrency=8)
        if not api_key:
            raise DomainValidationError("TOMORROW_IO_API_KEY is required for Tomorrow.io provider.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "tomorrow_io"

    async def _fetch_timelines(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        end_time_utc: datetime,
    ) -> list[WeatherForecastPoint]:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.tomorrow.io/v4/timelines",
            params={
                "location": f"{coordinate.lat},{coordinate.lon}",
                "fields": ",".join([
                    "temperature",
                    "windSpeed",
                    "windGust",
                    "rainIntensity",
                    "snowIntensity",
                    "visibility",
                    "humidity",
                    "weatherCode",
                ]),
                "timesteps": "1h",
                "units": "imperial",
                "startTime": start_time_utc.astimezone(UTC).isoformat(),
                "endTime": end_time_utc.astimezone(UTC).isoformat(),
                "apikey": self._api_key,
            },
        )
        timelines = data.get("data", {}).get("timelines", [])
        if not timelines:
            raise ExternalProviderError("Tomorrow.io returned empty timelines.", provider=self.provider_name)

        intervals = timelines[0].get("intervals", [])
        points: list[WeatherForecastPoint] = []
        for item in intervals:
            vals = item.get("values", {})
            ts = _parse_iso_utc(item["startTime"])
            code = str(vals.get("weatherCode", "1000"))
            points.append(
                WeatherForecastPoint(
                    coordinate=coordinate,
                    forecast_time_utc=ts,
                    temperature_f=float(vals.get("temperature", 55.0)),
                    wind_speed_mph=max(0.0, float(vals.get("windSpeed", 0.0))),
                    wind_gust_mph=max(0.0, float(vals.get("windGust", vals.get("windSpeed", 0.0)))),
                    rain_in_hr=max(0.0, float(vals.get("rainIntensity", 0.0))),
                    snow_in_hr=max(0.0, float(vals.get("snowIntensity", 0.0))),
                    visibility_miles=max(0.0, float(vals.get("visibility", 10.0))),
                    humidity_pct=float(vals.get("humidity", 50.0)),
                    condition_code=code,
                    condition_label=_tomorrow_code_label(code),
                    provider=self.provider_name,
                )
            )
        return points

    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        start = target_time_utc - timedelta(hours=1)
        end = target_time_utc + timedelta(hours=2)
        series = await self._fetch_timelines(coordinate, start, end)
        return min(series, key=lambda p: abs((p.forecast_time_utc - target_time_utc).total_seconds()))

    async def _get_hourly_series(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        hours: int,
    ) -> list[WeatherForecastPoint]:
        return await self._fetch_timelines(
            coordinate,
            start_time_utc,
            start_time_utc + timedelta(hours=hours),
        )


class WeatherApiWeatherService(BaseBatchWeatherService):
    """WeatherAPI.com Forecast API adapter."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        super().__init__(concurrency=8)
        if not api_key:
            raise DomainValidationError("WEATHERAPI_API_KEY is required for WeatherAPI provider.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "weatherapi"

    async def _fetch_days(self, coordinate: Coordinate, days: int = 3) -> list[WeatherForecastPoint]:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.weatherapi.com/v1/forecast.json",
            params={
                "key": self._api_key,
                "q": f"{coordinate.lat},{coordinate.lon}",
                "days": min(max(1, days), 3),
                "aqi": "no",
                "alerts": "no",
            },
        )
        forecast_days = data.get("forecast", {}).get("forecastday", [])
        if not forecast_days:
            raise ExternalProviderError("WeatherAPI returned no forecast days.", provider=self.provider_name)

        points: list[WeatherForecastPoint] = []
        for day in forecast_days:
            for hour in day.get("hour", []):
                ts = datetime.fromtimestamp(int(hour["time_epoch"]), tz=UTC)
                precip_in = max(0.0, float(hour.get("precip_in", 0.0)))
                snow_cm = max(0.0, float(hour.get("snow_cm", 0.0)))
                snow_in = round(snow_cm / CM_PER_INCH, 3)
                rain_in = 0.0 if snow_in > 0.05 and float(hour.get("temp_f", 40.0)) <= 32.0 else precip_in
                cond = hour.get("condition", {})
                points.append(
                    WeatherForecastPoint(
                        coordinate=coordinate,
                        forecast_time_utc=ts,
                        temperature_f=float(hour.get("temp_f", 55.0)),
                        wind_speed_mph=max(0.0, float(hour.get("wind_mph", 0.0))),
                        wind_gust_mph=max(0.0, float(hour.get("gust_mph", hour.get("wind_mph", 0.0)))),
                        rain_in_hr=round(rain_in, 3),
                        snow_in_hr=snow_in,
                        visibility_miles=max(0.0, float(hour.get("vis_miles", 10.0))),
                        humidity_pct=float(hour.get("humidity", 50.0)),
                        condition_code=str(cond.get("code", "1000")),
                        condition_label=str(cond.get("text", "Clear")),
                        provider=self.provider_name,
                    )
                )
        return points

    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        series = await self._fetch_days(coordinate, days=3)
        return min(series, key=lambda p: abs((p.forecast_time_utc - target_time_utc).total_seconds()))

    async def _get_hourly_series(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        hours: int,
    ) -> list[WeatherForecastPoint]:
        series = await self._fetch_days(coordinate, days=3)
        end = start_time_utc + timedelta(hours=hours)
        filtered = [p for p in series if start_time_utc <= p.forecast_time_utc <= end]
        return filtered or series[:hours]


class OpenWeatherWeatherService(BaseBatchWeatherService):
    """OpenWeatherMap 5-day / 3-hour Forecast API adapter."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        super().__init__(concurrency=8)
        if not api_key:
            raise DomainValidationError("OPENWEATHER_API_KEY is required for OpenWeather provider.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "openweather"

    async def _fetch_forecast(self, coordinate: Coordinate) -> list[WeatherForecastPoint]:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.openweathermap.org/data/2.5/forecast",
            params={
                "lat": coordinate.lat,
                "lon": coordinate.lon,
                "appid": self._api_key,
                "units": "imperial",
            },
        )
        items = data.get("list", [])
        if not items:
            raise ExternalProviderError("OpenWeather returned empty forecast list.", provider=self.provider_name)

        points: list[WeatherForecastPoint] = []
        for entry in items:
            ts = datetime.fromtimestamp(int(entry["dt"]), tz=UTC)
            main = entry.get("main", {})
            wind = entry.get("wind", {})
            rain_obj = entry.get("rain", {})
            snow_obj = entry.get("snow", {})
            weather_arr = entry.get("weather", [{}])

            rain_mm_hr = float(rain_obj.get("1h", float(rain_obj.get("3h", 0.0)) / 3.0))
            snow_mm_hr = float(snow_obj.get("1h", float(snow_obj.get("3h", 0.0)) / 3.0))
            vis_meters = float(entry.get("visibility", 10000))

            points.append(
                WeatherForecastPoint(
                    coordinate=coordinate,
                    forecast_time_utc=ts,
                    temperature_f=float(main.get("temp", 55.0)),
                    wind_speed_mph=max(0.0, float(wind.get("speed", 0.0))),
                    wind_gust_mph=max(0.0, float(wind.get("gust", wind.get("speed", 0.0)))),
                    rain_in_hr=round(max(0.0, rain_mm_hr / MM_PER_INCH), 3),
                    # OWM reports snow liquid equivalent in mm; 10:1 snow-to-liquid ratio
                    snow_in_hr=round(max(0.0, (snow_mm_hr / MM_PER_INCH) * 10.0), 3),
                    visibility_miles=round(max(0.0, vis_meters / 1609.344), 2),
                    humidity_pct=float(main.get("humidity", 50.0)),
                    condition_code=str(weather_arr[0].get("id", "800")),
                    condition_label=str(weather_arr[0].get("description", "Clear")).title(),
                    provider=self.provider_name,
                )
            )
        return points

    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        series = await self._fetch_forecast(coordinate)
        return min(series, key=lambda p: abs((p.forecast_time_utc - target_time_utc).total_seconds()))

    async def _get_hourly_series(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        hours: int,
    ) -> list[WeatherForecastPoint]:
        series = await self._fetch_forecast(coordinate)
        results: list[WeatherForecastPoint] = []
        for h in range(hours):
            t = start_time_utc + timedelta(hours=h)
            nearest = min(series, key=lambda p: abs((p.forecast_time_utc - t).total_seconds()))
            results.append(
                WeatherForecastPoint(
                    coordinate=nearest.coordinate,
                    forecast_time_utc=t,
                    temperature_f=nearest.temperature_f,
                    wind_speed_mph=nearest.wind_speed_mph,
                    wind_gust_mph=nearest.wind_gust_mph,
                    rain_in_hr=nearest.rain_in_hr,
                    snow_in_hr=nearest.snow_in_hr,
                    visibility_miles=nearest.visibility_miles,
                    humidity_pct=nearest.humidity_pct,
                    condition_code=nearest.condition_code,
                    condition_label=nearest.condition_label,
                    provider=self.provider_name,
                )
            )
        return results


class OpenMeteoWeatherService(BaseBatchWeatherService):
    """Open-Meteo hourly forecast adapter (production-grade, zero API key required)."""

    def __init__(
        self,
        http_client: ResilientHttpClient,
        base_url: str = "https://api.open-meteo.com",
    ) -> None:
        super().__init__(concurrency=12)
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self._series_cache: dict[tuple[float, float, int], list[WeatherForecastPoint]] = {}
        self._series_inflight: dict[
            tuple[float, float, int], asyncio.Future[list[WeatherForecastPoint]]
        ] = {}

    @property
    def provider_name(self) -> str:
        return "open_meteo"

    async def _fetch_hourly(
        self,
        coordinate: Coordinate,
        forecast_days: int = 3,
    ) -> list[WeatherForecastPoint]:
        days = min(max(1, forecast_days), 7)
        bucket_key = (round(coordinate.lat * 4) / 4.0, round(coordinate.lon * 4) / 4.0, days)
        if bucket_key in self._series_cache:
            return self._series_cache[bucket_key]
        if bucket_key in self._series_inflight:
            return await self._series_inflight[bucket_key]

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[list[WeatherForecastPoint]] = loop.create_future()
        self._series_inflight[bucket_key] = fut
        try:
            points = await self._fetch_hourly_uncached(coordinate, days)
            self._series_cache[bucket_key] = points
            if not fut.done():
                fut.set_result(points)
            return points
        except BaseException as exc:
            if not fut.done():
                fut.set_exception(exc)
            raise
        finally:
            self._series_inflight.pop(bucket_key, None)

    async def _fetch_hourly_uncached(
        self,
        coordinate: Coordinate,
        forecast_days: int = 3,
    ) -> list[WeatherForecastPoint]:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url=f"{self._base_url}/v1/forecast",
            params={
                "latitude": coordinate.lat,
                "longitude": coordinate.lon,
                "hourly": ",".join([
                    "temperature_2m",
                    "relative_humidity_2m",
                    "rain",
                    "snowfall",
                    "wind_speed_10m",
                    "wind_gusts_10m",
                    "visibility",
                    "weather_code",
                ]),
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "UTC",
                "forecast_days": min(max(1, forecast_days), 7),
            },
        )
        return self._parse_hourly_payload(data, coordinate)

    def _parse_hourly_payload(
        self,
        data: dict[str, Any],
        coordinate: Coordinate,
    ) -> list[WeatherForecastPoint]:
        hourly = data.get("hourly", {})
        times = hourly.get("time", [])
        if not times:
            raise ExternalProviderError("Open-Meteo returned no hourly series.", provider=self.provider_name)

        temps = hourly.get("temperature_2m", [])
        hums = hourly.get("relative_humidity_2m", [])
        rains = hourly.get("rain", [])
        snows = hourly.get("snowfall", [])
        winds = hourly.get("wind_speed_10m", [])
        gusts = hourly.get("wind_gusts_10m", [])
        vis_list = hourly.get("visibility", [])
        codes = hourly.get("weather_code", [])

        points: list[WeatherForecastPoint] = []
        for idx, ts_str in enumerate(times):
            ts = _parse_iso_utc(ts_str)
            code = str(codes[idx] if idx < len(codes) else 0)
            vis_ft_or_m = float(vis_list[idx]) if idx < len(vis_list) and vis_list[idx] is not None else 16093.0
            points.append(
                WeatherForecastPoint(
                    coordinate=coordinate,
                    forecast_time_utc=ts,
                    temperature_f=float(temps[idx]) if idx < len(temps) and temps[idx] is not None else 55.0,
                    wind_speed_mph=max(0.0, float(winds[idx]) if idx < len(winds) and winds[idx] is not None else 0.0),
                    wind_gust_mph=max(0.0, float(gusts[idx]) if idx < len(gusts) and gusts[idx] is not None else 0.0),
                    rain_in_hr=max(0.0, float(rains[idx]) if idx < len(rains) and rains[idx] is not None else 0.0),
                    snow_in_hr=max(0.0, float(snows[idx]) if idx < len(snows) and snows[idx] is not None else 0.0),
                    visibility_miles=round(max(0.0, vis_ft_or_m / 1609.344), 2),
                    humidity_pct=float(hums[idx]) if idx < len(hums) and hums[idx] is not None else 50.0,
                    condition_code=code,
                    condition_label=_wmo_code_label(int(float(code))),
                    provider=self.provider_name,
                )
            )
        return points

    async def _prefetch_batch_coordinates(
        self,
        coordinates: Sequence[Coordinate],
        forecast_days: int = 3,
    ) -> None:
        days = min(max(1, forecast_days), 7)
        unique_missing: dict[tuple[float, float, int], Coordinate] = {}
        for coord in coordinates:
            bkey = (round(coord.lat * 4) / 4.0, round(coord.lon * 4) / 4.0, days)
            if bkey not in self._series_cache and bkey not in unique_missing:
                unique_missing[bkey] = coord

        missing_items = list(unique_missing.items())
        chunk_size = 8
        chunks = [missing_items[i : i + chunk_size] for i in range(0, len(missing_items), chunk_size)]

        async def _fetch_chunk(chunk: list[tuple[tuple[float, float, int], Coordinate]]) -> None:
            async with self._semaphore:
                if len(chunk) == 1:
                    bkey, coord = chunk[0]
                    self._series_cache[bkey] = await self._fetch_hourly_uncached(coord, days)
                    return

                lats = ",".join(str(c.lat) for _, c in chunk)
                lons = ",".join(str(c.lon) for _, c in chunk)
                data = await self._http.request_json(
                    provider=self.provider_name,
                    method="GET",
                    url=f"{self._base_url}/v1/forecast",
                    params={
                        "latitude": lats,
                        "longitude": lons,
                        "hourly": ",".join([
                            "temperature_2m",
                            "relative_humidity_2m",
                            "rain",
                            "snowfall",
                            "wind_speed_10m",
                            "wind_gusts_10m",
                            "visibility",
                            "weather_code",
                        ]),
                        "temperature_unit": "fahrenheit",
                        "wind_speed_unit": "mph",
                        "precipitation_unit": "inch",
                        "timezone": "UTC",
                        "forecast_days": days,
                    },
                )
                items = data.get("items")
                if isinstance(items, list) and len(items) == len(chunk):
                    for (bkey, coord), item_payload in zip(chunk, items, strict=True):
                        self._series_cache[bkey] = self._parse_hourly_payload(item_payload, coord)
                else:
                    for bkey, coord in chunk:
                        self._series_cache[bkey] = self._parse_hourly_payload(data, coord)

        if chunks:
            await asyncio.gather(*(_fetch_chunk(ch) for ch in chunks))

    async def get_batch_forecasts(
        self,
        requests: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherForecastPoint]:
        await self._prefetch_batch_coordinates([coord for coord, _ in requests], forecast_days=4)
        return await super().get_batch_forecasts(requests)

    async def get_48h_heatmap(
        self,
        southwest: Coordinate,
        northeast: Coordinate,
        start_time_utc: datetime,
        hours: int = 48,
    ) -> list[HeatmapCell]:
        grid = _grid_points(southwest, northeast, steps=3)
        await self._prefetch_batch_coordinates(grid, forecast_days=3)
        return await super().get_48h_heatmap(southwest, northeast, start_time_utc, hours)

    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        series = await self._fetch_hourly(coordinate, forecast_days=3)
        return min(series, key=lambda p: abs((p.forecast_time_utc - target_time_utc).total_seconds()))

    async def _get_hourly_series(
        self,
        coordinate: Coordinate,
        start_time_utc: datetime,
        hours: int,
    ) -> list[WeatherForecastPoint]:
        series = await self._fetch_hourly(coordinate, forecast_days=3)
        end = start_time_utc + timedelta(hours=hours)
        filtered = [p for p in series if start_time_utc <= p.forecast_time_utc < end]
        return filtered or series[:hours]


def _tomorrow_code_label(code: str) -> str:
    return {
        "1000": "Clear",
        "1100": "Mostly Clear",
        "1101": "Partly Cloudy",
        "1001": "Cloudy",
        "2000": "Fog",
        "4000": "Drizzle",
        "4001": "Rain",
        "4200": "Light Rain",
        "4201": "Heavy Rain",
        "5000": "Snow",
        "5100": "Light Snow",
        "5101": "Heavy Snow",
        "8000": "Thunderstorm",
    }.get(code, "Variable")


def _wmo_code_label(code: int) -> str:
    if code == 0:
        return "Clear Sky"
    if code in (1, 2, 3):
        return "Partly Cloudy"
    if code in (45, 48):
        return "Fog"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "Rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow"
    if code in (95, 96, 99):
        return "Thunderstorm"
    return "Overcast"
