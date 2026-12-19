from django.contrib import admin

from apps.weather.models import WeatherObservation


@admin.register(WeatherObservation)
class WeatherObservationAdmin(admin.ModelAdmin):
    list_display = ("checkpoint", "forecast_time_utc", "temperature_f", "wind_speed_mph", "rain_in_hr", "snow_in_hr", "provider")
    list_filter = ("provider",)
