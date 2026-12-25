from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme

from .models import GENRE_EN, Profile, Review, ReviewReply, Song, SongPreview, SongReaction
from .text import bilingual, in_language

admin.site.site_header = bilingual("إدارة مازيكا سكيبر", "Mazika Skipper admin")
admin.site.site_title = bilingual("إدارة مازيكا سكيبر", "Mazika Skipper admin")
admin.site.index_title = bilingual("لوحة الإدارة", "Dashboard")

STATUS_TEXT = {
    "pending": ("بانتظار المراجعة", "Waiting for review"),
    "approved": ("منشورة", "Published"),
    "rejected": ("مرفوضة", "Rejected"),
}


@admin.register(SongReaction)
class SongReactionAdmin(admin.ModelAdmin):
    list_display = ("song", "user", "kind", "created_at")
    list_filter = ("kind",)
    search_fields = ("song__title", "song__artist", "user__username")
    list_select_related = ("song", "user")
    raw_id_fields = ("song", "user")


class SongPreviewInline(admin.StackedInline):
    model = SongPreview
    fields = ("apple_url",)


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "genre_label", "status_badge", "submitted_by", "review_buttons", "pin_button")
    list_display_links = ("title",)
    list_filter = ("status", "genre", "featured", "year")
    search_fields = ("title", "artist", "genre")
    readonly_fields = ("submitted_by", "reviewed_by", "reviewed_at", "created_at")
    list_select_related = ("submitted_by",)
    inlines = (SongPreviewInline,)
    actions = ("approve_requests", "reject_requests", "pin_songs", "unpin_songs")

    def save_model(self, request, song, form, change):
        """A decision made in the song's own form is signed like one made with the buttons."""
        if "status" in form.changed_data and song.status != "pending":
            song.reviewed_by, song.reviewed_at = request.user, timezone.now()
        super().save_model(request, song, form, change)

    def save_formset(self, request, form, formset, change):
        """A new Apple Music link is looked up again the next time the song is played."""
        super().save_formset(request, form, formset, change)
        if formset.model is SongPreview:
            changed = [inline.instance.pk for inline in formset.forms if "apple_url" in inline.changed_data and inline.instance.pk]
            SongPreview.objects.filter(pk__in=changed).update(audio_url="", checked_at=None)

    def get_urls(self):
        review = path("<int:pk>/review/<str:decision>/", self.admin_site.admin_view(self.review_view),
                      name="music_song_review")
        return [review, *super().get_urls()]

    @staticmethod
    def _go_back(request):
        """Return to the page the moderator came from (the dashboard or the song list)."""
        target = request.POST.get("next") or request.META.get("HTTP_REFERER", "")
        if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
            target = reverse("admin:music_song_changelist")
        return redirect(target)

    def review_view(self, request, pk, decision):
        """One decision on one song, from the dashboard or the song list:
        publish or reject it, or pin it to (or take it off) the home page chart."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if decision not in ("approve", "reject", "pin", "unpin"):
            raise PermissionDenied
        song = get_object_or_404(Song, pk=pk)
        if not self.has_change_permission(request, song):
            raise PermissionDenied
        if decision == "approve":
            song.approve(request.user)
            message = in_language(f"انتشرت «{song.title}».", f"“{song.title}” is now published.")
        elif decision == "reject":
            song.reject(request.user)
            message = in_language(f"انرفضت «{song.title}».", f"“{song.title}” was rejected.")
        else:
            song.featured = decision == "pin"
            song.save(update_fields=["featured"])
            message = (in_language(f"«{song.title}» صارت بأول قائمة الأعلى تقييمًا.", f"“{song.title}” is pinned to the chart.")
                       if song.featured else
                       in_language(f"«{song.title}» رجعت لترتيبها حسب التقييم.", f"“{song.title}” is no longer pinned."))
        # Recorded in the admin's history, like any other change.
        field = "status" if decision in ("approve", "reject") else "featured"
        self.log_change(request, song, [{"changed": {"fields": [field]}}])
        self.message_user(request, message)
        return self._go_back(request)

    @admin.display(description=bilingual("النوع", "Genre"), ordering="genre")
    def genre_label(self, song):
        return in_language(song.genre, GENRE_EN.get(song.genre, song.genre))

    @admin.display(description=bilingual("الحالة", "Status"), ordering="status")
    def status_badge(self, song):
        arabic, english = STATUS_TEXT.get(song.status, (song.status, song.status))
        return format_html('<span class="status-badge is-{}">{}</span>', song.status, in_language(arabic, english))

    @admin.display(description=bilingual("مراجعة", "Review"))
    def review_buttons(self, song):
        # The song list is itself a form, so the buttons send it to the review URL with formaction.
        def url(decision):
            return reverse("admin:music_song_review", args=[song.pk, decision])

        publish, reject = in_language("انشرها", "Publish"), in_language("ارفضها", "Reject")
        if song.status == "pending":
            return format_html(
                '<span class="review-buttons">'
                '<button class="review-button is-publish" formaction="{}" formmethod="post">{}</button>'
                '<button class="review-button" formaction="{}" formmethod="post">{}</button></span>',
                url("approve"), publish, url("reject"), reject)
        if song.status == "rejected":
            return format_html('<button class="review-button" formaction="{}" formmethod="post">{}</button>',
                               url("approve"), publish)
        return format_html('<button class="review-button" formaction="{}" formmethod="post">{}</button>',
                           url("reject"), in_language("أخفِها", "Unpublish"))

    @admin.display(description=bilingual("القائمة", "Chart"), ordering="-featured")
    def pin_button(self, song):
        if song.status != "approved":
            return ""
        url = reverse("admin:music_song_review", args=[song.pk, "unpin" if song.featured else "pin"])
        if song.featured:
            return format_html('<button class="review-button is-pinned" formaction="{}" formmethod="post">'
                               '<span class="pin-lamp" aria-hidden="true"></span>{}</button>',
                               url, in_language("شيلها", "Unpin"))
        return format_html('<button class="review-button" formaction="{}" formmethod="post">{}</button>',
                           url, in_language("ثبّتها", "Pin"))

    @admin.action(description=bilingual("ثبّت الأغاني المحددة بالقائمة", "Pin selected songs to the chart"))
    def pin_songs(self, request, queryset):
        count = queryset.filter(status="approved").update(featured=True)
        self.message_user(request, in_language(f"انثبتت {count} أغنية.", f"Pinned {count} song(s)."))

    @admin.action(description=bilingual("شيل الأغاني المحددة من القائمة", "Unpin selected songs"))
    def unpin_songs(self, request, queryset):
        count = queryset.update(featured=False)
        self.message_user(request, in_language(f"انشال تثبيت {count} أغنية.", f"Unpinned {count} song(s)."))

    @admin.action(description=bilingual("انشر الأغاني المحددة", "Publish selected songs"))
    def approve_requests(self, request, queryset):
        songs = list(queryset)  # read first: on a list filtered by status, the queryset empties as songs change
        for song in songs:
            song.approve(request.user)
        count = len(songs)
        self.message_user(request, in_language(f"انتشرت {count} أغنية.", f"Published {count} song(s)."))

    @admin.action(description=bilingual("ارفض الأغاني المحددة", "Reject selected songs"))
    def reject_requests(self, request, queryset):
        songs = list(queryset)
        for song in songs:
            song.reject(request.user)
        count = len(songs)
        self.message_user(request, in_language(f"انرفضت {count} أغنية.", f"Rejected {count} song(s)."))


class ReplyInline(admin.TabularInline):
    model = ReviewReply
    extra = 0
    fields = ("user", "text", "created_at")
    readonly_fields = ("user", "created_at")


@admin.register(ReviewReply)
class ReviewReplyAdmin(admin.ModelAdmin):
    list_display = ("user", "replying_to", "short_text", "created_at")
    search_fields = ("text", "user__username", "review__user__username", "review__song__title")
    list_select_related = ("user", "review__user", "review__song")
    readonly_fields = ("review", "user", "created_at")

    @admin.display(description=bilingual("رد على", "Replying to"))
    def replying_to(self, reply):
        return f"{reply.review.user} ({reply.review.song.title})"

    @admin.display(description=bilingual("الرد", "Reply"))
    def short_text(self, reply):
        return reply.text if len(reply.text) <= 80 else reply.text[:80] + "…"


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    inlines = (ReplyInline,)
    list_display = ("song", "user", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("song__title", "user__username", "comment")
    list_select_related = ("song", "user")

    def save_formset(self, request, form, formset, change):
        """A reply a moderator writes under a rating is their own."""
        for reply in formset.save(commit=False):
            if reply.user_id is None:
                reply.user = request.user
        formset.save()


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "has_photo")
    search_fields = ("user__username", "display_name", "bio")

    @admin.display(boolean=True, description=bilingual("صورة", "Photo"))
    def has_photo(self, profile):
        return bool(profile.photo)
