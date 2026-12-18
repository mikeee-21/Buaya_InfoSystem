from django.contrib import admin
from apps.residents.models import Household, Resident, Zone

admin.site.register(Household)


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "description", "created_at")


@admin.register(Resident)
class ResidentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "zone", "sex", "date_of_birth", "is_voter", "status", "is_archived")
    list_filter = ("zone", "sex", "is_voter", "is_pwd", "is_solo_parent", "status", "is_archived")
    search_fields = ("first_name", "last_name", "email")
