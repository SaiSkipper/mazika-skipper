from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.functional import lazy
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language

from .models import GENRE_EN, Profile, Review, Song


def _in_language(arabic, english):
    """A label shown in the admin's current language (the project has no translation files)."""
    return english if (get_language() or "ar").startswith("en") else arabic


bilingual = lazy(_in_language, str)

admin.site.site_header = bilingual("إدارة مازيكا سكيبر", "Mazika Skipper admin")
admin.site.site_title = bilingual("إدارة مازيكا سكيبر", "Mazika Skipper admin")
admin.site.index_title = bilingual("لوحة الإدارة", "Dashboard")

STATUS_TEXT = {
    "pending": ("بانتظار المراجعة", "Waiting for review"),
    "approved": ("منشورة", "Published"),
    "rejected": ("مرفوضة", "Rejected"),
}


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "genre_label", "status_badge", "submitted_by", "review_buttons")
    list_display_links = ("title",)
    list_filter = ("status", "genre", "featured", "year")
    search_fields = ("title", "artist", "genre")
    readonly_fields = ("submitted_by", "reviewed_by", "reviewed_at", "created_at")
    list_select_related = ("submitted_by",)
    actions = ("approve_requests", "reject_requests")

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
        """Publish or reject one song from the dashboard or the song list."""
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if decision not in ("approve", "reject"):
            raise PermissionDenied
        song = get_object_or_404(Song, pk=pk)
        if not self.has_change_permission(request, song):
            raise PermissionDenied
        # Recorded in the admin's history, like any other change.
        self.log_change(request, song, [{"changed": {"fields": ["status"]}}])
        if decision == "approve":
            song.approve(request.user)
            self.message_user(request, _in_language(f"انتشرت «{song.title}».", f"“{song.title}” is now published."))
        else:
            song.reject(request.user)
            self.message_user(request, _in_language(f"انرفضت «{song.title}».", f"“{song.title}” was rejected."))
        return self._go_back(request)

    @admin.display(description=bilingual("النوع", "Genre"), ordering="genre")
    def genre_label(self, song):
        return _in_language(song.genre, GENRE_EN.get(song.genre, song.genre))

    @admin.display(description=bilingual("الحالة", "Status"), ordering="status")
    def status_badge(self, song):
        arabic, english = STATUS_TEXT.get(song.status, (song.status, song.status))
        return format_html('<span class="status-badge is-{}">{}</span>', song.status, _in_language(arabic, english))

    @admin.display(description=bilingual("مراجعة", "Review"))
    def review_buttons(self, song):
        # The song list is itself a form, so the buttons send it to the review URL with formaction.
        url = lambda decision: reverse("admin:music_song_review", args=[song.pk, decision])
        publish, reject = _in_language("انشرها", "Publish"), _in_language("ارفضها", "Reject")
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
                           url("reject"), _in_language("أخفِها", "Unpublish"))

    @admin.action(description=bilingual("انشر الأغاني المحددة", "Publish selected songs"))
    def approve_requests(self, request, queryset):
        songs = list(queryset)  # read first: on a list filtered by status, the queryset empties as songs change
        for song in songs:
            song.approve(request.user)
        count = len(songs)
        self.message_user(request, _in_language(f"انتشرت {count} أغنية.", f"Published {count} song(s)."))

    @admin.action(description=bilingual("ارفض الأغاني المحددة", "Reject selected songs"))
    def reject_requests(self, request, queryset):
        songs = list(queryset)
        for song in songs:
            song.reject(request.user)
        count = len(songs)
        self.message_user(request, _in_language(f"انرفضت {count} أغنية.", f"Rejected {count} song(s)."))


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("song", "user", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("song__title", "user__username", "comment")
    list_select_related = ("song", "user")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "has_photo")
    search_fields = ("user__username", "bio")

    @admin.display(boolean=True, description=bilingual("صورة", "Photo"))
    def has_photo(self, profile):
        return bool(profile.photo)
