from datetime import date, time
import json
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView, UpdateView
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.events.forms import CalendarEventForm
from apps.events.models import CalendarEvent


class PublicCalendarView(TemplateView):
    template_name = "events/public_calendar.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["upcoming_events"] = CalendarEvent.objects.filter(event_date__gte=date.today())[:10]
        return ctx


class EventFeedJSONView(View):
    """Public FullCalendar v6 JSON feed (no internal admin_id leaked!)."""

    def get(self, request):
        events = CalendarEvent.objects.all()
        start = (request.GET.get("start") or "")[:10]
        end = (request.GET.get("end") or "")[:10]
        if start and end:
            try:
                events = events.filter(event_date__range=[date.fromisoformat(start), date.fromisoformat(end)])
            except ValueError:
                pass
        data = [
            {
                "id": e.pk,
                "title": e.title,
                "start": f"{e.event_date.isoformat()}T{e.start_time.strftime('%H:%M:%S')}",
                "end": f"{e.event_date.isoformat()}T{e.end_time.strftime('%H:%M:%S')}",
                "backgroundColor": e.color,
                "borderColor": e.color,
                "extendedProps": {
                    "description": e.description,
                    "event_date": e.event_date.isoformat(),
                    "start_time": e.start_time.strftime("%H:%M"),
                    "end_time": e.end_time.strftime("%H:%M"),
                },
            }
            for e in events
        ]
        return JsonResponse(data, safe=False)


class AdminCalendarView(RolePermissionRequiredMixin, TemplateView):
    required_permission = "events.manage"
    template_name = "events/admin_calendar.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = kwargs.get("form") or CalendarEventForm()
        ctx["events"] = CalendarEvent.objects.order_by("-event_date", "start_time")[:30]
        return ctx

    def post(self, request):
        form = CalendarEventForm(request.POST)
        if form.is_valid():
            ev = form.save(commit=False)
            ev.created_by = request.user
            ev.save()
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="events_calendarevent",
                reference_id=ev.pk,
                description=f"Scheduled event '{ev.title}' on {ev.event_date}.",
                request=request,
            )
            messages.success(request, f"Event '{ev.title}' scheduled.")
            return redirect("events:admin_calendar")
        return self.render_to_response(self.get_context_data(form=form))


class AdminEventUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "events.manage"
    model = CalendarEvent
    form_class = CalendarEventForm
    template_name = "events/admin_event_edit.html"
    success_url = reverse_lazy("events:admin_calendar")

    def form_valid(self, form):
        response = super().form_valid(form)
        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="events_calendarevent",
            reference_id=self.object.pk,
            description=f"Updated event '{self.object.title}' ({self.object.event_date}).",
            request=self.request,
        )
        messages.success(self.request, f"Event '{self.object.title}' updated.")
        return response


class AdminEventRescheduleView(RolePermissionRequiredMixin, View):
    """CSRF-protected JSON endpoint for FullCalendar drag-and-drop date updates (timezone-safe)."""

    required_permission = "events.manage"

    def post(self, request, pk):
        ev = get_object_or_404(CalendarEvent, pk=pk)
        try:
            payload = json.loads(request.body.decode("utf-8"))
            new_date = date.fromisoformat(payload["event_date"])
            new_start = time.fromisoformat(payload.get("start_time", ev.start_time.strftime("%H:%M")))
            new_end = time.fromisoformat(payload.get("end_time", ev.end_time.strftime("%H:%M")))
        except (KeyError, ValueError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid date/time payload."}, status=400)

        if new_end <= new_start:
            return JsonResponse({"error": "End time must be after start time."}, status=400)

        ev.event_date = new_date
        ev.start_time = new_start
        ev.end_time = new_end
        ev.save(update_fields=["event_date", "start_time", "end_time", "updated_at"])
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="events_calendarevent",
            reference_id=ev.pk,
            description=f"Rescheduled event '{ev.title}' to {ev.event_date}.",
            request=request,
        )
        return JsonResponse({"success": True})


class AdminEventDeleteView(RolePermissionRequiredMixin, View):
    required_permission = "events.manage"

    def post(self, request, pk):
        ev = get_object_or_404(CalendarEvent, pk=pk)
        title = ev.title
        ev.delete()
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.DELETE,
            target_table="events_calendarevent",
            reference_id=pk,
            description=f"Deleted calendar event '{title}'.",
            request=request,
        )
        messages.success(request, f"Event '{title}' deleted.")
        return redirect("events:admin_calendar")
