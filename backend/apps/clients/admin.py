from django.contrib import admin

from .models import Owner, Pet, Species


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    list_display = ["species_name", "consultation_group"]
    list_filter = ["consultation_group"]
    search_fields = ["species_name"]


class PetInline(admin.TabularInline):
    model = Pet
    extra = 0
    fields = ["name", "species", "breed", "status"]


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    list_display = ["national_id", "first_name", "last_name", "phone", "preferred_contact_channel"]
    search_fields = ["national_id", "first_name", "last_name", "email", "pets__name"]
    list_filter = ["preferred_contact_channel"]
    raw_id_fields = ["user"]
    inlines = [PetInline]


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ["name", "species", "owner", "status"]
    list_filter = ["species", "status"]
    search_fields = ["name", "owner__first_name", "owner__last_name", "owner__national_id"]
    autocomplete_fields = ["owner", "species"]
