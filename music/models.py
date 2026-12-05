import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .text import bilingual


def _random_upload_path(folder, filename):
    """Store uploads under a random name.

    The visitor's original file name is dropped (it can contain personal details),
    and the random name means an image is only reachable by someone who was shown
    its link: images of pending or rejected songs cannot be guessed.
    """
    extension = Path(filename).suffix.lower()[:10]
    return f"{folder}/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{extension}"


def profile_photo_path(instance, filename):
    return _random_upload_path("profile_photos", filename)


def song_cover_path(instance, filename):
    return _random_upload_path("song_covers", filename)


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(
        bilingual("الاسم الظاهر", "Display name"), max_length=40, blank=True,
        help_text=bilingual("الاسم اللي بيشوفه الناس. إذا تركته فاضي بيظهر اسم المستخدم.",
                            "The name people see. Leave it empty to show your username."),
    )
    photo = models.ImageField("الصورة الشخصية", upload_to=profile_photo_path, blank=True)
    bio = models.TextField("نبذة عني", max_length=500, blank=True)
    instagram_url = models.URLField("Instagram", blank=True)
    tiktok_url = models.URLField("TikTok", blank=True)
    youtube_url = models.URLField("YouTube", blank=True)
    x_url = models.URLField("X", blank=True)
    website_url = models.URLField("موقع إلكتروني", blank=True)

    class Meta:
        verbose_name = "ملف شخصي"
        verbose_name_plural = "الملفات الشخصية"

    def __str__(self):
        return self.display_name or self.user.username


GENRE_CHOICES = [
    ("طرب عربي", "طرب عربي"),
    ("روك عربي", "روك عربي"),
    ("إندي عربي", "إندي عربي"),
    ("بوب", "بوب"),
    ("هيب هوب", "هيب هوب"),
    ("روك", "روك"),
    ("إندي بوب", "إندي بوب"),
    ("جاز", "جاز"),
    ("كلاسيكي", "كلاسيكي"),
    ("إلكتروني", "إلكتروني"),
    ("متنوع", "متنوع"),
]

# English names for the genres, shown when the site is in English.
GENRE_EN = {
    "طرب عربي": "Arabic Classics",
    "روك عربي": "Arabic Rock",
    "إندي عربي": "Arabic Indie",
    "بوب": "Pop",
    "هيب هوب": "Hip-Hop",
    "روك": "Rock",
    "إندي بوب": "Indie Pop",
    "جاز": "Jazz",
    "كلاسيكي": "Classical",
    "إلكتروني": "Electronic",
    "متنوع": "Various",
}


class Song(models.Model):
    title = models.CharField("اسم الأغنية", max_length=120)
    artist = models.CharField("الفنان", max_length=120)
    year = models.PositiveSmallIntegerField("سنة الإصدار", null=True, blank=True)
    genre = models.CharField("النوع الموسيقي", max_length=60, choices=GENRE_CHOICES, default="متنوع")
    cover_url = models.URLField("رابط صورة الأغنية", blank=True)
    cover_image = models.ImageField("صورة الأغنية", upload_to=song_cover_path, blank=True)
    song_url = models.URLField("رابط الاستماع للأغنية", blank=True)
    description = models.TextField("نبذة", max_length=3000, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="song_submissions", verbose_name="مقدم الطلب")
    status = models.CharField("حالة الطلب", max_length=12, choices=[("pending", "بانتظار الموافقة"), ("approved", "مقبول"), ("rejected", "مرفوض")], default="pending")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_songs", verbose_name="راجع الطلب")
    reviewed_at = models.DateTimeField("تاريخ المراجعة", null=True, blank=True)
    featured = models.BooleanField(
        bilingual("مثبّتة بالقائمة", "Pinned to the chart"), default=False,
        help_text=bilingual("بتظهر بأول قائمة الأعلى تقييمًا بالصفحة الرئيسية.",
                            "Shown first in the home page chart of top-rated songs."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-featured", "-created_at", "title"]
        verbose_name = "أغنية"
        verbose_name_plural = "الأغاني"

    def __str__(self):
        return f"{self.title} — {self.artist}"

    def approve(self, reviewer):
        self.status = "approved"
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.save(update_fields=["status", "reviewed_by", "reviewed_at"])

    def reject(self, reviewer):
        self.status = "rejected"
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.save(update_fields=["status", "reviewed_by", "reviewed_at"])

    @property
    def average_rating(self):
        result = self.reviews.aggregate(value=models.Avg("rating"))["value"]
        return round(result, 1) if result else None


class Review(models.Model):
    """A listener's post about a song: their rating (with an optional note),
    or a comment without stars. Each listener rates a song once and can
    comment as often as they like; only ratings count toward the average."""

    song = models.ForeignKey(Song, on_delete=models.CASCADE, related_name="reviews", verbose_name="الأغنية")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="music_reviews")
    rating = models.PositiveSmallIntegerField("التقييم", null=True, blank=True,
                                              validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField("رأيك", max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["song", "user"], condition=models.Q(rating__isnull=False),
                                    name="one_rating_per_user_song"),
            # A post is either a rating or a comment with text, never empty.
            models.CheckConstraint(condition=models.Q(rating__isnull=False) | ~models.Q(comment=""),
                                   name="review_has_rating_or_comment"),
        ]
        verbose_name = "مراجعة"
        verbose_name_plural = "المراجعات"

    @property
    def is_comment(self):
        return self.rating is None

    def __str__(self):
        return f"{self.user} — {self.song} ({self.rating}/5)" if self.rating else f"{self.user} — {self.song}: {self.comment[:40]}"


class ReviewReply(models.Model):
    """A listener's answer to someone's rating. Replies are one level deep:
    every reply belongs to a rating, never to another reply."""

    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="replies", verbose_name=bilingual("التقييم", "Rating"))
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_replies",
                             verbose_name=bilingual("الكاتب", "Author"))
    text = models.TextField(bilingual("الرد", "Reply"), max_length=500)
    created_at = models.DateTimeField(bilingual("الوقت", "Posted at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = bilingual("رد", "reply")
        verbose_name_plural = bilingual("الردود", "replies")

    def __str__(self):
        return f"{self.user} → {self.review.user}: {self.text[:40]}"
