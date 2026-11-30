from django.contrib import admin

from .models import Appointment, Room, VeterinarianSchedule, VeterinarianTimeOff


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["room_number_name", "location", "status"]
    list_filter = ["status", "location"]
    search_fields = ["room_number_name", "location"]


@admin.register(VeterinarianSchedule)
class VeterinarianScheduleAdmin(admin.ModelAdmin):
    list_display = ["veterinarian", "day_of_week", "start_time", "end_time"]
    list_filter = ["day_of_week"]
    raw_id_fields = ["veterinarian"]


@admin.register(VeterinarianTimeOff)
class VeterinarianTimeOffAdmin(admin.ModelAdmin):
    list_display = ["veterinarian", "start_at", "end_at", "reason"]
    raw_id_fields = ["veterinarian"]


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = [
        "pet",
        "owner",
        "veterinarian",
        "room",
        "service_type",
        "scheduled_start",
        "status",
    ]
    list_filter = ["status", "service_type"]
    search_fields = ["pet__name", "owner__national_id", "initial_reason"]
    raw_id_fields = ["pet", "owner", "veterinarian", "room"]
