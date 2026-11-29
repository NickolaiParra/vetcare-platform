from django.contrib import admin

from .models import Cage, Hospitalization, RoundObservation, StatusChange


@admin.register(Cage)
class CageAdmin(admin.ModelAdmin):
    list_display = ["cage_code", "ward_location", "occupancy_status"]
    list_filter = ["occupancy_status", "ward_location"]
    search_fields = ["cage_code", "ward_location"]


class RoundObservationInline(admin.TabularInline):
    model = RoundObservation
    extra = 0
    fields = ["observed_at", "staff_user", "notes"]
    raw_id_fields = ["staff_user"]


class StatusChangeInline(admin.TabularInline):
    model = StatusChange
    extra = 0
    fields = ["changed_at", "changed_by", "previous_status", "new_status"]
    raw_id_fields = ["changed_by"]


@admin.register(Hospitalization)
class HospitalizationAdmin(admin.ModelAdmin):
    list_display = ["pet", "cage", "current_status", "admission_date", "discharge_date"]
    list_filter = ["current_status", "cage__ward_location"]
    search_fields = ["pet__name", "cage__cage_code", "pet__owner__national_id"]
    raw_id_fields = ["pet", "admitted_by"]
    inlines = [StatusChangeInline, RoundObservationInline]
