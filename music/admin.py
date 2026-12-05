from django.contrib import admin
from .models import Profile, Song, Review


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "genre", "year", "status", "submitted_by", "created_at")
    list_filter = ("status", "genre", "featured", "year")
    search_fields = ("title", "artist", "genre")
    readonly_fields = ("submitted_by", "reviewed_by", "reviewed_at", "created_at")
    actions = ("approve_requests", "reject_requests")

    @admin.action(description="Approve selected song requests")
    def approve_requests(self, request, queryset):
        count = 0
        for song in queryset:
            song.approve(request.user)
            count += 1
        self.message_user(request, f"Approved {count} song request(s).")

    @admin.action(description="Reject selected song requests")
    def reject_requests(self, request, queryset):
        count = 0
        for song in queryset:
            song.reject(request.user)
            count += 1
        self.message_user(request, f"Rejected {count} song request(s).")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("song", "user", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("song__title", "user__username", "comment")


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "has_photo")
    search_fields = ("user__username", "bio")

    @admin.display(boolean=True, description="Photo")
    def has_photo(self, profile):
        return bool(profile.photo)
