from django.contrib import admin
from apps.blotter.models import BlotterCase, IncidentReport, IncidentType, SeverityLevel

admin.site.register(BlotterCase)
admin.site.register(IncidentType)
admin.site.register(SeverityLevel)
admin.site.register(IncidentReport)
