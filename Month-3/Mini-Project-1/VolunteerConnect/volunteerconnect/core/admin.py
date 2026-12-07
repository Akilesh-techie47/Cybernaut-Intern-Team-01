from django.contrib import admin

from .models import (
    Announcement,
    Attendance,
    AuditLog,
    Event,
    Membership,
    Organization,
    Profile,
    Shift,
    Signup,
    Zone,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Stateful records must change through core.services, never through admin."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "slug", "description")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "role", "status", "joined_at")
    list_filter = ("role", "status", "organization")
    search_fields = ("user__username", "organization__name", "organization__slug")


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "description")


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "zone", "starts_at", "ends_at", "status")
    list_filter = ("status", "zone")
    search_fields = ("title", "description")
    date_hierarchy = "starts_at"


@admin.register(Shift)
class ShiftAdmin(ReadOnlyAdmin):
    list_display = ("title", "event", "zone", "starts_at", "ends_at", "capacity", "status")
    list_filter = ("status", "zone", "event")
    search_fields = ("title", "event__title", "zone__name")
    date_hierarchy = "starts_at"
    readonly_fields = [field.name for field in Shift._meta.fields]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "approved")
    list_filter = ("approved",)
    search_fields = ("user__username", "user__first_name", "user__last_name")
    autocomplete_fields = ("user",)


@admin.register(Signup)
class SignupAdmin(ReadOnlyAdmin):
    list_display = ("volunteer", "shift", "status", "approved_at", "created_at")
    list_filter = ("status", "shift__zone", "shift__event")
    search_fields = ("volunteer__username", "shift__title", "request_token")
    readonly_fields = [field.name for field in Signup._meta.fields]


@admin.register(Attendance)
class AttendanceAdmin(ReadOnlyAdmin):
    list_display = ("signup", "checked_in_at", "checked_out_at", "recorded_by")
    list_filter = ("signup__shift__zone",)
    search_fields = ("signup__volunteer__username", "signup__shift__title")
    readonly_fields = [field.name for field in Attendance._meta.fields]


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "zone", "event", "is_public", "created_at")
    list_filter = ("is_public", "zone", "event")
    search_fields = ("title", "body")
    date_hierarchy = "created_at"


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyAdmin):
    list_display = ("created_at", "actor", "action", "target_type", "target_id", "result")
    list_filter = ("result", "action", "target_type")
    search_fields = ("actor__username", "action", "target_id", "reason", "request_id")
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in AuditLog._meta.fields]


admin.site.site_header = "VolunteerConnect administration"
admin.site.site_title = "VolunteerConnect admin"
admin.site.index_title = "Roster and coordination"
