from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.users.models import AuditLog, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "fleet_unit_number", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Logistics Profile", {"fields": ("role", "fleet_unit_number", "phone_number")}),
    )


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "resource_type", "resource_id", "user", "created_at")
    list_filter = ("action", "resource_type")
    readonly_fields = ("id", "user", "action", "resource_type", "resource_id", "ip_address", "correlation_id", "metadata", "created_at")
