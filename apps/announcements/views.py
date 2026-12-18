from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import ListView, UpdateView
from apps.announcements.forms import AnnouncementForm
from apps.announcements.models import (
    Announcement,
    AnnouncementComment,
    AnnouncementImage,
    AnnouncementLike,
    AnnouncementType,
    generate_guest_alias,
)
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.core.mixins import RolePermissionRequiredMixin
from apps.core.uploads import validate_safe_image


def _announcement_queryset():
    return (
        Announcement.objects.select_related("announcement_type", "author")
        .prefetch_related(
            "images",
            Prefetch(
                "comments",
                queryset=AnnouncementComment.objects.select_related("author").order_by("-created_at"),
            ),
        )
        .annotate(like_count=Count("likes", distinct=True), comment_count=Count("comments", distinct=True))
        .order_by("-created_at")
    )


class PublicAnnouncementListView(ListView):
    model = Announcement
    template_name = "announcements/public_list.html"
    context_object_name = "announcements"
    paginate_by = 8

    def get_queryset(self):
        qs = _announcement_queryset()
        q = (self.request.GET.get("q") or "").strip()
        type_id = (self.request.GET.get("type") or "").strip()
        date_str = (self.request.GET.get("date") or "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
        if type_id.isdigit():
            qs = qs.filter(announcement_type_id=int(type_id))
        if date_str:
            qs = qs.filter(created_at__date=date_str)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["types"] = AnnouncementType.objects.all()
        ctx["filters"] = self.request.GET
        if self.request.user.is_authenticated:
            ctx["liked_ids"] = set(
                AnnouncementLike.objects.filter(user=self.request.user).values_list("announcement_id", flat=True)
            )
        else:
            skey = self.request.session.session_key
            ctx["liked_ids"] = (
                set(
                    AnnouncementLike.objects.filter(user__isnull=True, session_key=skey).values_list(
                        "announcement_id", flat=True
                    )
                )
                if skey
                else set()
            )
        return ctx


class PublicCommentCreateView(View):
    def post(self, request, pk):
        ann = get_object_or_404(Announcement, pk=pk)
        body = (request.POST.get("body") or "").strip()
        alias = (request.POST.get("guest_alias") or "").strip()[:60]
        if not body:
            messages.error(request, "Comment cannot be empty.")
            return redirect(request.POST.get("next") or "announcements:public_list")

        if request.user.is_authenticated:
            comment = AnnouncementComment.objects.create(announcement=ann, author=request.user, body=body)
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="announcements_comment",
                reference_id=comment.pk,
                description=f"Commented on announcement '{ann.title}'.",
                request=request,
            )
        else:
            AnnouncementComment.objects.create(
                announcement=ann,
                guest_alias=alias or generate_guest_alias(),
                body=body,
            )
        messages.success(request, "Comment posted.")
        return redirect(request.POST.get("next") or "announcements:public_list")


class AnnouncementToggleLikeView(View):
    """Per-user or per-session like toggle (never wipes other users' likes!)."""

    def post(self, request, pk):
        ann = get_object_or_404(Announcement, pk=pk)
        if request.user.is_authenticated:
            like = AnnouncementLike.objects.filter(announcement=ann, user=request.user).first()
            if like:
                like.delete()
            else:
                AnnouncementLike.objects.create(announcement=ann, user=request.user)
        else:
            if not request.session.session_key:
                request.session.create()
            skey = request.session.session_key
            like = AnnouncementLike.objects.filter(announcement=ann, user__isnull=True, session_key=skey).first()
            if like:
                like.delete()
            else:
                AnnouncementLike.objects.create(announcement=ann, session_key=skey)
        return redirect(request.POST.get("next") or "announcements:public_list")


# ==================== ADMIN ANNOUNCEMENTS ====================


class AdminAnnouncementListView(RolePermissionRequiredMixin, ListView):
    required_permission = "announcements.manage"
    model = Announcement
    template_name = "announcements/admin_list.html"
    context_object_name = "announcements"
    paginate_by = 10

    def get_queryset(self):
        qs = _announcement_queryset()
        q = (self.request.GET.get("q") or "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = kwargs.get("form") or AnnouncementForm()
        ctx["q"] = (self.request.GET.get("q") or "").strip()
        return ctx

    def post(self, request):
        form = AnnouncementForm(request.POST)
        files = request.FILES.getlist("images")
        valid_files = []
        for f in files:
            try:
                validate_safe_image(f)
                valid_files.append(f)
            except ValidationError as exc:
                form.add_error(None, f"{f.name}: {exc.messages[0]}")

        if form.is_valid():
            ann = form.save(commit=False)
            ann.author = request.user
            ann.save()
            for f in valid_files:
                AnnouncementImage.objects.create(announcement=ann, image=f)
            log_activity(
                actor=request.user,
                action_type=AuditLog.ActionType.CREATE,
                target_table="announcements_announcement",
                reference_id=ann.pk,
                description=f"Published announcement '{ann.title}' ({len(valid_files)} image(s)).",
                request=request,
            )
            messages.success(request, f"Announcement '{ann.title}' published.")
            return redirect("announcements:admin_list")
        self.object_list = self.get_queryset()
        return render(request, self.template_name, self.get_context_data(form=form))


class AdminAnnouncementUpdateView(RolePermissionRequiredMixin, UpdateView):
    required_permission = "announcements.manage"
    model = Announcement
    form_class = AnnouncementForm
    template_name = "announcements/admin_edit.html"
    success_url = reverse_lazy("announcements:admin_list")

    def form_valid(self, form):
        files = self.request.FILES.getlist("images")
        for f in files:
            try:
                validate_safe_image(f)
            except ValidationError as exc:
                form.add_error(None, f"{f.name}: {exc.messages[0]}")
                return self.form_invalid(form)

        response = super().form_valid(form)
        # Safe DB-backed image removal (never trusting arbitrary paths!)
        remove_ids = self.request.POST.getlist("remove_image_ids")
        if remove_ids:
            for img in self.object.images.filter(pk__in=[i for i in remove_ids if i.isdigit()]):
                img.delete()
        for f in files:
            AnnouncementImage.objects.create(announcement=self.object, image=f)

        log_activity(
            actor=self.request.user,
            action_type=AuditLog.ActionType.UPDATE,
            target_table="announcements_announcement",
            reference_id=self.object.pk,
            description=f"Updated announcement '{self.object.title}'.",
            request=self.request,
        )
        messages.success(self.request, f"Announcement '{self.object.title}' updated.")
        return response


class AdminAnnouncementDeleteView(RolePermissionRequiredMixin, View):
    required_permission = "announcements.manage"

    def post(self, request, pk):
        ann = get_object_or_404(Announcement, pk=pk)
        title = ann.title
        # Delete images individually so disk files are also cleanly unlinked
        for img in ann.images.all():
            img.delete()
        ann.delete()
        log_activity(
            actor=request.user,
            action_type=AuditLog.ActionType.DELETE,
            target_table="announcements_announcement",
            reference_id=pk,
            description=f"Deleted announcement '{title}'.",
            request=request,
        )
        messages.success(request, f"Announcement '{title}' deleted.")
        return redirect("announcements:admin_list")


class AdminCommentDeleteView(RolePermissionRequiredMixin, View):
    required_permission = "announcements.manage"

    def post(self, request, pk):
        comment = get_object_or_404(AnnouncementComment, pk=pk)
        comment.delete()
        messages.success(request, "Comment removed.")
        return redirect("announcements:admin_list")
