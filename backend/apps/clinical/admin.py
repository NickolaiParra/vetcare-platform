from django.contrib import admin
from django.contrib.admin.utils import unquote

from . import services
from .models import AuditAction, AuditLog, ConsultationRecord


@admin.register(ConsultationRecord)
class ConsultationRecordAdmin(admin.ModelAdmin):
    """Solo lectura: las historias se escriben y corrigen por la API, con versiones (BR_11)."""

    list_display = ["pet", "veterinarian", "consultation_date", "version"]
    list_filter = ["consultation_date"]
    search_fields = ["pet__name", "pet__owner__national_id"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def change_view(self, request, object_id, form_url="", extra_context=None):
        # Abrir una historia en el admin también es verla (NFR_20, BR_12).
        record = self.get_object(request, unquote(object_id))
        if request.method == "GET" and record is not None:
            services.log_access(request.user, [record], AuditAction.VIEW)
        return super().change_view(request, object_id, form_url, extra_context)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["performed_at", "user", "action", "consultation_record"]
    list_filter = ["action"]
    search_fields = ["user__email", "consultation_record__pet__name"]

    # La bitácora es de solo lectura.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
