from django.contrib import admin
from apps.documents.models import CertificateType, DocumentRequest

admin.site.register(CertificateType)
admin.site.register(DocumentRequest)
