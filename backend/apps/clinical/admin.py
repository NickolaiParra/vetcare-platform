from django.contrib import admin

from .models import AuditLog, ConsultationRecord


@admin.register(ConsultationRecord)
class ConsultationRecordAdmin(admin.ModelAdmin):
    list_display = ["pet", "veterinarian", "consultation_date", "version"]
    list_filter = ["consultation_date"]
    search_fields = ["pet__name", "pet__owner__national_id", "diagnosis"]
    raw_id_fields = ["pet", "veterinarian", "previous_version"]

    # Las entradas clínicas no se borran (BR_11).
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["performed_at", "user", "action", "consultation_record"]
    list_filter = ["action"]
    search_fields = ["user__email"]

    # La bitácora es de solo lectura.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
