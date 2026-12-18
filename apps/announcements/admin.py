from django.contrib import admin
from apps.announcements.models import Announcement, AnnouncementComment, AnnouncementImage, AnnouncementType

admin.site.register(AnnouncementType)
admin.site.register(Announcement)
admin.site.register(AnnouncementImage)
admin.site.register(AnnouncementComment)
