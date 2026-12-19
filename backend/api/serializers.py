"""DRF Serializers with strict input validation, XSS sanitization, and explicit field allowlists."""

from __future__ import annotations

import re

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.users.models import AuditLog, User

CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
HTML_TAG_RE = re.compile(r"<[^>]*>")


def sanitize_text(value: str) -> str:
    cleaned = CONTROL_CHAR_RE.sub("", value)
    cleaned = HTML_TAG_RE.sub("", cleaned)
    return cleaned.strip()


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(min_length=3, max_length=64)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=10, max_length=128)
    fleet_unit_number = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    phone_number = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")

    def validate_username(self, value: str) -> str:
        cleaned = sanitize_text(value)
        if not re.match(r"^[a-zA-Z0-9_.-]+$", cleaned):
            raise serializers.ValidationError("Username may only contain letters, numbers, _, ., and -.")
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("Username is already taken.")
        return cleaned

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("Email is already registered.")
        return email

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, max_length=128)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class RefreshTokenInputSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "role", "fleet_unit_number", "phone_number", "created_at")
        read_only_fields = fields


class CoordinateInputSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lon = serializers.FloatField(min_value=-180.0, max_value=180.0)


class RoutePlanRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(min_length=2, max_length=255)
    destination = serializers.CharField(min_length=2, max_length=255)
    waypoints = serializers.ListField(
        child=serializers.CharField(min_length=2, max_length=255),
        max_length=3,
        required=False,
        default=list,
    )
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.FloatField(min_value=0.0, max_value=160_000.0)
    checkpoint_interval_miles = serializers.IntegerField(min_value=1, max_value=250, default=25)
    expected_speed_mph = serializers.FloatField(min_value=15.0, max_value=85.0, required=False, allow_null=True)
    avoid_tolls = serializers.BooleanField(default=False)
    origin_coords = CoordinateInputSerializer(required=False, allow_null=True)
    destination_coords = CoordinateInputSerializer(required=False, allow_null=True)
    routing_provider = serializers.ChoiceField(
        choices=["openrouteservice", "mapbox", "here", "graphhopper", "osrm"],
        required=False,
        allow_null=True,
    )
    weather_provider = serializers.ChoiceField(
        choices=["tomorrow_io", "weatherapi", "openweather", "open_meteo"],
        required=False,
        allow_null=True,
    )

    def validate_origin(self, value: str) -> str:
        return sanitize_text(value)

    def validate_destination(self, value: str) -> str:
        return sanitize_text(value)


class WeatherQuerySerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["point", "heatmap"], default="point")
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0, required=False)
    lon = serializers.FloatField(min_value=-180.0, max_value=180.0, required=False)
    eta = serializers.DateTimeField(required=False)
    load_weight_lbs = serializers.FloatField(min_value=0.0, max_value=160_000.0, default=40_000.0)
    sw_lat = serializers.FloatField(min_value=-90.0, max_value=90.0, required=False)
    sw_lon = serializers.FloatField(min_value=-180.0, max_value=180.0, required=False)
    ne_lat = serializers.FloatField(min_value=-90.0, max_value=90.0, required=False)
    ne_lon = serializers.FloatField(min_value=-180.0, max_value=180.0, required=False)
    hours = serializers.IntegerField(min_value=1, max_value=48, default=48)
    weather_provider = serializers.ChoiceField(
        choices=["tomorrow_io", "weatherapi", "openweather", "open_meteo"],
        required=False,
    )

    def validate(self, attrs):  # type: ignore[no-untyped-def]
        mode = attrs.get("mode", "point")
        if mode == "point":
            if attrs.get("lat") is None or attrs.get("lon") is None:
                raise serializers.ValidationError("lat and lon are required when mode=point.")
        else:
            for field in ("sw_lat", "sw_lon", "ne_lat", "ne_lon"):
                if attrs.get(field) is None:
                    raise serializers.ValidationError(f"{field} is required when mode=heatmap.")
        return attrs


class AuditLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True, default="system")

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "username",
            "action",
            "resource_type",
            "resource_id",
            "ip_address",
            "correlation_id",
            "metadata",
            "created_at",
        )
        read_only_fields = fields
