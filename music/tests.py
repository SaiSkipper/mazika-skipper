import io
import os
import subprocess
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import RegistrationForm
from .genres import GENRE_LOOKS
from .mentions import find_accounts, mentioned_names, render_with_mentions
from .models import GENRE_CHOICES, Profile, Review, ReviewReply, Song, SongPreview
from .previews import best_match, tone_of
from .security import client_ip

BASE_DIR = Path(__file__).resolve().parent.parent
TEMP_MEDIA = tempfile.mkdtemp(prefix="mazika-test-media-")


def png_upload(name="my holiday photo.png", size=(10, 10), mode="RGB"):
    buffer = io.BytesIO()
    Image.new(mode, size).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class SettingsTests(TestCase):
    def import_settings(self, **env):
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
        clean_env.update(env)
        return subprocess.run(
            [sys.executable, "-c", "import moodboard.settings as s; print(s.DEBUG, getattr(s, 'SESSION_COOKIE_SECURE', False))"],
            cwd=BASE_DIR, env=clean_env, capture_output=True, text=True,
        )

    def test_refuses_to_start_without_secret_key_when_debug_is_off(self):
        result = self.import_settings()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY must be set", result.stderr)

    def test_debug_is_off_and_cookies_secure_by_default(self):
        result = self.import_settings(DJANGO_SECRET_KEY="x" * 50)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "False True")

    def test_debug_mode_runs_without_secret_key(self):
        result = self.import_settings(DJANGO_DEBUG="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().split()[0], "True")


@override_settings(SECURE_SSL_REDIRECT=False)
class LoginLockoutTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("sara", password="correct-horse-battery")

    def login(self, password):
        return self.client.post(reverse("login"), {"username": "sara", "password": password})

    def test_locks_after_five_wrong_passwords(self):
        for _ in range(5):
            self.login("wrong")
        response = self.login("correct-horse-battery")
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_correct_password_still_works_before_limit(self):
        for _ in range(3):
            self.login("wrong")
        response = self.login("correct-horse-battery")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))

    def test_registration_logs_the_new_user_in(self):
        response = self.client.post(reverse("register"), {
            "username": "newlistener", "password1": "tune-in-tonight-42", "password2": "tune-in-tonight-42",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class UploadTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("omar", password="correct-horse-battery")
        self.client.force_login(self.user)

    def submit(self, image):
        return self.client.post(reverse("submit_song"), {
            "title": "Song", "artist": "Artist", "genre": "بوب", "cover_image": image, "description": "",
        })

    def test_uploaded_image_gets_a_random_name(self):
        response = self.submit(png_upload())
        self.assertEqual(response.status_code, 302)
        name = Song.objects.get().cover_image.name
        self.assertNotIn("holiday", name)
        self.assertRegex(name, r"^song_covers/\d{4}/\d{2}/[0-9a-f]{32}\.png$")

    @override_settings(MAX_IMAGE_PIXELS=100)
    def test_rejects_images_with_huge_dimensions(self):
        response = self.submit(png_upload(size=(20, 20)))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Song.objects.exists())

    def test_rejects_oversized_request_before_reading_it(self):
        response = self.client.post(reverse("submit_song"), data=b"", content_type="application/octet-stream",
                                    CONTENT_LENGTH=str(11 * 1024 * 1024))
        self.assertEqual(response.status_code, 413)


class ClientIpTests(TestCase):
    def request(self, forwarded=None):
        extra = {"REMOTE_ADDR": "10.0.0.1"}
        if forwarded:
            extra["HTTP_X_FORWARDED_FOR"] = forwarded
        return RequestFactory().get("/", **extra)

    @override_settings(PROXY_COUNT=0)
    def test_ignores_forwarded_header_without_proxy(self):
        self.assertEqual(client_ip(self.request("6.6.6.6")), "10.0.0.1")

    @override_settings(PROXY_COUNT=1)
    def test_uses_address_seen_by_trusted_proxy(self):
        # The visitor forged "6.6.6.6"; the proxy appended the real address.
        self.assertEqual(client_ip(self.request("6.6.6.6, 203.0.113.7")), "203.0.113.7")


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class PageRenderTests(TestCase):
    """Every page renders in both languages, logged in and out."""

    def setUp(self):
        self.user = get_user_model().objects.create_user("lina", password="correct-horse-battery")
        self.song = Song.objects.create(title="Song", artist="Artist", genre="بوب", status="approved",
                                        description="A story", submitted_by=self.user)
        Song.objects.create(title="Hidden", artist="Nobody", genre="جاز", status="pending")

    def pages(self):
        return [
            reverse("home"), reverse("home") + "?genre=بوب", reverse("home") + "?q=nothing-matches",
            reverse("song_detail", args=[self.song.pk]), reverse("public_profile", args=["lina"]),
            reverse("login"), reverse("register"),
        ]

    def test_pages_render_in_both_languages(self):
        for language in ("ar", "en"):
            for logged_in in (False, True):
                self.client.logout()
                if logged_in:
                    self.client.force_login(self.user)
                self.client.cookies["django_language"] = language
                urls = self.pages() + ([reverse("submit_song"), reverse("profile_photo")] if logged_in else [])
                for url in urls:
                    with self.subTest(url=url, language=language, logged_in=logged_in):
                        response = self.client.get(url)
                        self.assertEqual(response.status_code, 200)
                        self.assertContains(response, 'dir="rtl"' if language == "ar" else 'dir="ltr"')

    def test_genre_tabs_list_only_published_genres(self):
        response = self.client.get(reverse("home") + "?genre=بوب")
        self.assertEqual([g["genre"] for g in response.context["all_genres"]], ["بوب"])


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class ProfileAndReviewTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user("lina", password="correct-horse-battery")
        self.visitor = users.create_user("omar", password="correct-horse-battery")
        self.published = Song.objects.create(title="Published", artist="A", status="approved", submitted_by=self.owner)
        self.waiting = Song.objects.create(title="Waiting", artist="B", status="pending", submitted_by=self.owner)
        self.client.cookies["django_language"] = "en"

    def profile_page(self):
        return self.client.get(reverse("public_profile", args=["lina"]))

    def test_visitors_see_only_published_songs(self):
        self.client.force_login(self.visitor)
        response = self.profile_page()
        self.assertContains(response, "Published")
        self.assertNotContains(response, "Waiting")

    def test_owner_sees_their_requests_and_status(self):
        self.client.force_login(self.owner)
        response = self.profile_page()
        self.assertContains(response, "Waiting")
        self.assertContains(response, "Waiting for review")

    def test_ratings_of_unpublished_songs_are_hidden(self):
        Review.objects.create(song=self.waiting, user=self.owner, rating=4)
        self.assertEqual(list(self.profile_page().context["reviews"]), [])

    def test_viewing_a_profile_does_not_create_one(self):
        self.profile_page()
        self.assertFalse(Profile.objects.filter(user=self.owner).exists())

    def test_existing_rating_is_shown_for_editing(self):
        Review.objects.create(song=self.published, user=self.visitor, rating=2, comment="meh")
        self.client.force_login(self.visitor)
        response = self.client.get(reverse("song_detail", args=[self.published.pk]))
        self.assertEqual(response.context["form"].instance.rating, 2)
        self.assertContains(response, "Update my rating")

    def test_rating_is_saved_once_per_listener(self):
        self.client.force_login(self.visitor)
        url = reverse("add_review", args=[self.published.pk])
        self.client.post(url, {"rating": 3, "comment": ""})
        self.client.post(url, {"rating": 5, "comment": "better on a second listen"})
        self.assertEqual(Review.objects.get(user=self.visitor).rating, 5)

    def test_invalid_rating_is_rejected(self):
        self.client.force_login(self.visitor)
        self.client.post(reverse("add_review", args=[self.published.pk]), {"rating": 9})
        self.assertFalse(Review.objects.exists())

    def test_rating_needs_post(self):
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(reverse("add_review", args=[self.published.pk])).status_code, 405)

    def test_home_is_split_into_pages(self):
        for n in range(12):
            Song.objects.create(title=f"Extra {n}", artist="C", status="approved")
        first = self.client.get(reverse("home"))
        second = self.client.get(reverse("home") + "?page=2")
        self.assertEqual(len(first.context["songs"]), 12)
        self.assertEqual(len(second.context["songs"]), 1)
        self.assertContains(first, "13 songs")

    def test_missing_page_uses_the_site_404(self):
        response = self.client.get(reverse("song_detail", args=[self.waiting.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "This page doesn't exist", status_code=404)


class SeedDemoTests(TestCase):
    @override_settings(DEBUG=True)
    def test_fills_the_site_once(self):
        call_command("seed_demo", stdout=io.StringIO())
        call_command("seed_demo", stdout=io.StringIO())  # a second run adds nothing
        self.assertEqual(Song.objects.filter(status="approved").count(), 14)
        self.assertEqual(Song.objects.filter(status="pending").count(), 1)
        self.assertEqual(Review.objects.filter(rating__isnull=False).count(), 11)
        self.assertEqual(Review.objects.filter(rating__isnull=True).count(), 3)
        self.assertEqual(ReviewReply.objects.count(), 4)
        self.assertTrue(get_user_model().objects.get(username="lina").check_password("listen-to-the-story"))

    @override_settings(DEBUG=True)
    def test_leaves_existing_songs_and_accounts_alone(self):
        rejected = Song.objects.create(title="Yellow", artist="Coldplay", status="rejected")
        get_user_model().objects.create_user("lina", password="her-own-password")
        call_command("seed_demo", stdout=io.StringIO())
        rejected.refresh_from_db()
        self.assertEqual(rejected.status, "rejected")
        self.assertTrue(get_user_model().objects.get(username="lina").check_password("her-own-password"))

    def test_refuses_to_run_in_production(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=io.StringIO())
        self.assertFalse(Song.objects.exists())


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class AdminReviewTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.moderator = users.create_superuser("mod", password="correct-horse-battery")
        self.song = Song.objects.create(title="Waiting song", artist="A", status="pending")
        self.client.force_login(self.moderator)
        self.client.cookies["django_language"] = "en"

    def review(self, decision, **data):
        return self.client.post(reverse("admin:music_song_review", args=[self.song.pk, decision]), data)

    def test_dashboard_lists_waiting_songs(self):
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "Waiting for review")
        self.assertContains(response, "Waiting song")

    def test_publish_from_the_dashboard(self):
        response = self.review("approve", next=reverse("admin:index"))
        self.assertRedirects(response, reverse("admin:index"))
        self.song.refresh_from_db()
        self.assertEqual((self.song.status, self.song.reviewed_by), ("approved", self.moderator))
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.song.pk)).exists())

    def test_reject(self):
        self.review("reject")
        self.song.refresh_from_db()
        self.assertEqual(self.song.status, "rejected")

    def test_outside_return_address_is_ignored(self):
        response = self.review("approve", next="https://evil.example/")
        self.assertRedirects(response, reverse("admin:music_song_changelist"))

    def test_needs_post_and_a_known_decision(self):
        url = reverse("admin:music_song_review", args=[self.song.pk, "approve"])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.review("delete").status_code, 403)
        self.song.refresh_from_db()
        self.assertEqual(self.song.status, "pending")

    def test_staff_without_song_permission_cannot_review(self):
        clerk = get_user_model().objects.create_user("clerk", password="correct-horse-battery", is_staff=True)
        self.client.force_login(clerk)
        self.assertEqual(self.review("approve").status_code, 403)
        self.assertNotContains(self.client.get(reverse("admin:index")), "Waiting song")

    def test_song_list_shows_status_and_buttons(self):
        response = self.client.get(reverse("admin:music_song_changelist"))
        self.assertContains(response, "status-badge is-pending")
        self.assertContains(response, reverse("admin:music_song_review", args=[self.song.pk, "approve"]))

    def test_a_status_changed_in_the_song_form_is_signed(self):
        self.client.post(reverse("admin:music_song_change", args=[self.song.pk]),
                         {"title": "Waiting song", "artist": "A", "genre": "متنوع", "status": "approved",
                          "preview-TOTAL_FORMS": 0, "preview-INITIAL_FORMS": 0})
        self.song.refresh_from_db()
        self.assertEqual((self.song.status, self.song.reviewed_by), ("approved", self.moderator))
        self.assertIsNotNone(self.song.reviewed_at)

    def test_a_moderator_can_reply_from_the_rating_form(self):
        listener = get_user_model().objects.create_user("lina")
        review = Review.objects.create(song=self.song, user=listener, rating=5)
        response = self.client.post(reverse("admin:music_review_change", args=[review.pk]), {
            "song": self.song.pk, "user": listener.pk, "rating": 5, "comment": "",
            "replies-TOTAL_FORMS": 1, "replies-INITIAL_FORMS": 0, "replies-0-text": "Thanks!", "replies-0-review": review.pk})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ReviewReply.objects.get().user, self.moderator)


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class ChartTests(TestCase):
    def setUp(self):
        self.listeners = [get_user_model().objects.create_user(f"l{n}", password="correct-horse-battery") for n in range(3)]

    def song(self, title, ratings=(), **fields):
        song = Song.objects.create(title=title, artist="A", status=fields.pop("status", "approved"), **fields)
        for listener, rating in zip(self.listeners, ratings, strict=False):
            Review.objects.create(song=song, user=listener, rating=rating)
        return song

    def chart(self):
        context = self.client.get(reverse("home")).context
        return [s.title for s in context["pinned"]], [s.title for s in context["top_rated"]]

    def test_best_rated_first_and_more_ratings_win_ties(self):
        self.song("Good", ratings=(4,))
        self.song("Best", ratings=(5,))
        self.song("Best and popular", ratings=(5, 5))
        self.song("Unrated")
        self.song("Hidden", ratings=(5,), status="pending")
        self.assertEqual(self.chart(), ([], ["Best and popular", "Best", "Good"]))

    def test_pinned_songs_come_first_and_the_chart_holds_five(self):
        self.song("Pinned", featured=True)
        for n in range(6):
            self.song(f"Rated {n}", ratings=(5 - n % 5,))
        pinned, top_rated = self.chart()
        self.assertEqual(pinned, ["Pinned"])
        self.assertEqual(len(top_rated), 4)
        self.assertNotIn("Pinned", top_rated)

    def test_moderator_pins_and_unpins_a_song(self):
        song = self.song("Pick me")
        self.client.force_login(get_user_model().objects.create_superuser("mod", password="correct-horse-battery"))
        self.client.post(reverse("admin:music_song_review", args=[song.pk, "pin"]))
        self.assertEqual(self.chart()[0], ["Pick me"])
        self.client.post(reverse("admin:music_song_review", args=[song.pk, "unpin"]))
        self.assertEqual(self.chart()[0], [])


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class ReplyTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.rater = users.create_user("lina", password="correct-horse-battery")
        self.replier = users.create_user("omar", password="correct-horse-battery")
        self.song = Song.objects.create(title="Song", artist="A", status="approved")
        self.review = Review.objects.create(song=self.song, user=self.rater, rating=4, comment="Lovely")
        self.client.cookies["django_language"] = "en"

    def reply(self, text="I agree", review=None):
        return self.client.post(reverse("add_reply", args=[(review or self.review).pk]), {"text": text})

    def test_listener_replies_and_the_reply_shows(self):
        self.client.force_login(self.replier)
        response = self.reply("<b>I agree</b>")
        reply = ReviewReply.objects.get()
        self.assertRedirects(response, reverse("song_detail", args=[self.song.pk]) + f"#reply-{reply.pk}",
                             fetch_redirect_response=False)
        page = self.client.get(reverse("song_detail", args=[self.song.pk]))
        self.assertContains(page, "&lt;b&gt;I agree&lt;/b&gt;")  # shown as text, not HTML
        self.assertContains(page, f'id="reply-box-{self.review.pk}"')
        # The rating and the reply each have one Reply link to that box; only the reply can be deleted.
        self.assertContains(page, f'href="#reply-box-{self.review.pk}" data-reply', count=2)
        self.assertContains(page, reverse("delete_reply", args=[reply.pk]))

    def test_visitors_see_no_reply_links_or_box(self):
        ReviewReply.objects.create(review=self.review, user=self.replier, text="Hi")
        page = self.client.get(reverse("song_detail", args=[self.song.pk]))
        self.assertContains(page, "Hi")
        self.assertNotContains(page, 'href="#reply-box-')
        self.assertNotContains(page, 'class="reply-box"')

    def test_visitors_must_log_in(self):
        response = self.reply()
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
        self.assertFalse(ReviewReply.objects.exists())

    def test_empty_or_long_replies_are_refused(self):
        self.client.force_login(self.replier)
        self.reply("")
        self.reply("x" * 501)
        self.assertFalse(ReviewReply.objects.exists())

    def test_no_replies_on_unpublished_songs(self):
        hidden = Song.objects.create(title="Hidden", artist="B", status="pending")
        review = Review.objects.create(song=hidden, user=self.rater, rating=3)
        self.client.force_login(self.replier)
        self.assertEqual(self.reply(review=review).status_code, 404)

    def test_only_the_author_or_a_moderator_deletes(self):
        reply = ReviewReply.objects.create(review=self.review, user=self.replier, text="Mine")
        url = reverse("delete_reply", args=[reply.pk])
        self.client.force_login(self.rater)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.replier)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertFalse(ReviewReply.objects.exists())

    def test_song_page_query_count_does_not_grow_with_replies(self):
        self.client.force_login(self.replier)
        url = reverse("song_detail", args=[self.song.pk])
        ReviewReply.objects.create(review=self.review, user=self.rater, text="First")
        with CaptureQueriesContext(connection) as one_reply:
            self.client.get(url)
        for n in range(5):
            ReviewReply.objects.create(review=self.review, user=self.rater, text=f"Reply {n}")
        with CaptureQueriesContext(connection) as six_replies:
            self.client.get(url)
        self.assertEqual(len(six_replies), len(one_reply))



@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class CommentTests(TestCase):
    def setUp(self):
        self.listener = get_user_model().objects.create_user("lina", password="correct-horse-battery")
        self.other = get_user_model().objects.create_user("omar", password="correct-horse-battery")
        self.song = Song.objects.create(title="Song", artist="A", status="approved")
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.listener)

    def comment(self, text="So good"):
        return self.client.post(reverse("add_comment", args=[self.song.pk]), {"comment": text})

    def test_a_listener_can_comment_many_times_besides_their_rating(self):
        self.client.post(reverse("add_review", args=[self.song.pk]), {"rating": 4, "comment": "Nice"})
        self.comment("First thought")
        self.comment("Second thought")
        self.assertEqual(Review.objects.filter(user=self.listener).count(), 3)
        page = self.client.get(reverse("song_detail", args=[self.song.pk]))
        self.assertContains(page, "First thought")
        self.assertContains(page, "Second thought")
        self.assertEqual(page.context["own_review"].rating, 4)

    def test_comments_do_not_change_the_rating(self):
        Review.objects.create(song=self.song, user=self.other, rating=2)
        self.comment()
        page = self.client.get(reverse("song_detail", args=[self.song.pk]))
        self.assertEqual(page.context["song"].rating_avg, 2)
        self.assertEqual([s.review_count for s in self.client.get(reverse("home")).context["top_rated"]], [1])

    def test_updating_the_rating_leaves_comments_alone(self):
        self.comment("Keep me")
        self.client.post(reverse("add_review", args=[self.song.pk]), {"rating": 5})
        self.client.post(reverse("add_review", args=[self.song.pk]), {"rating": 3})
        self.assertEqual(Review.objects.get(user=self.listener, rating__isnull=False).rating, 3)
        self.assertTrue(Review.objects.filter(comment="Keep me", rating__isnull=True).exists())

    def test_empty_comment_is_refused(self):
        self.comment("")
        self.assertFalse(Review.objects.exists())

    def test_a_rating_is_still_required_in_the_rating_form(self):
        self.client.post(reverse("add_review", args=[self.song.pk]), {"comment": "No stars"})
        self.assertFalse(Review.objects.exists())

    def test_only_the_author_deletes_a_comment_and_ratings_cannot_be_deleted_here(self):
        mine = Review.objects.create(song=self.song, user=self.listener, comment="Mine")
        theirs = Review.objects.create(song=self.song, user=self.other, comment="Theirs")
        rating = Review.objects.create(song=self.song, user=self.listener, rating=5)
        self.assertEqual(self.client.post(reverse("delete_comment", args=[theirs.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("delete_comment", args=[rating.pk])).status_code, 404)
        self.client.post(reverse("delete_comment", args=[mine.pk]))
        self.assertEqual(set(Review.objects.values_list("pk", flat=True)), {theirs.pk, rating.pk})


class MentionTests(TestCase):
    def test_finds_names_but_not_email_addresses_or_a_final_dot(self):
        self.assertEqual(mentioned_names("Thanks @sara. Ask @omar_1 or mail me@example.com"), {"sara", "omar_1"})
        self.assertEqual(mentioned_names("شكرًا @لينا!"), {"لينا"})

    def test_links_only_known_accounts_and_escapes_the_rest(self):
        html = render_with_mentions("@sara <b>hi</b> @ghost\nbye", {"sara": "sara"})
        self.assertIn(f'<a class="mention" href="{reverse("public_profile", args=["sara"])}">@sara</a>', html)
        self.assertIn("&lt;b&gt;hi&lt;/b&gt;", html)
        self.assertIn("@ghost<br>bye", html)


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class ThreadPageTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.lina = users.create_user("lina", password="correct-horse-battery")
        self.omar = users.create_user("omar", password="correct-horse-battery")
        self.song = Song.objects.create(title="Song", artist="A", status="approved")
        self.review = Review.objects.create(song=self.song, user=self.lina, rating=4)
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.omar)

    def page(self):
        return self.client.get(reverse("song_detail", args=[self.song.pk]))

    def test_mentions_link_to_profiles_on_the_song_page(self):
        ReviewReply.objects.create(review=self.review, user=self.omar, text="@lina agreed")
        self.assertContains(self.page(), f'href="{reverse("public_profile", args=["lina"])}">@lina</a>')

    def test_mentions_ignore_letter_case(self):
        ReviewReply.objects.create(review=self.review, user=self.omar, text="@LINA agreed")
        page = self.page()
        self.assertContains(page, f'href="{reverse("public_profile", args=["lina"])}">@lina</a>')
        self.assertNotContains(page, "@LINA")

    def test_every_reply_can_be_answered(self):
        ReviewReply.objects.create(review=self.review, user=self.lina, text="One")
        self.assertContains(self.page(), 'data-mention="lina"')

    def test_threads_longer_than_three_fold(self):
        for n in range(5):
            ReviewReply.objects.create(review=self.review, user=self.omar, text=f"Reply {n}")
        page = self.page()
        self.assertContains(page, 'class="reply is-extra"', count=2)
        self.assertContains(page, "Show 2 more replies")

    def test_short_threads_do_not_fold(self):
        for n in range(3):
            ReviewReply.objects.create(review=self.review, user=self.omar, text=f"Reply {n}")
        self.assertNotContains(self.page(), "<button class=\"replies-more\"")

    def test_a_flood_of_mentions_does_not_break_the_page(self):
        # More names than SQLite accepts in one condition.
        names = [f"n{n}" for n in range(1200)]
        for start in range(0, len(names), 80):
            text = "@LINA " + " ".join("@" + name for name in names[start:start + 80])
            Review.objects.create(song=self.song, user=self.omar, comment=text[:500])
        self.assertContains(self.page(), ">@lina</a>", count=15)


class UsernameTests(TestCase):
    def test_a_name_differing_only_in_letter_case_is_taken(self):
        get_user_model().objects.create_user("sara", password="correct-horse-battery")
        form = RegistrationForm(data={"username": "Sara", "password1": "a-long-passphrase-42",
                                      "password2": "a-long-passphrase-42"})
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_mentioned_names_are_found_in_one_query(self):
        users = get_user_model().objects
        users.create_user("sara")
        users.create_user("Omar.K")
        with self.assertNumQueries(1):
            accounts = find_accounts({"SARA", "omar.k", "ghost"})
        self.assertEqual(accounts, {"sara": "sara", "omar.k": "Omar.K"})
        self.assertEqual(find_accounts(set()), {})


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class DisplayNameTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.sara = users.create_user("sara", password="correct-horse-battery")
        self.omar = users.create_user("omar", password="correct-horse-battery")
        self.client.cookies["django_language"] = "en"
        self.client.force_login(self.sara)

    def save_profile(self, **fields):
        return self.client.post(reverse("profile_photo"), {"username": "sara", "display_name": "", "bio": "", **fields})

    def test_display_name_shows_with_the_username_beside_it(self):
        Profile.objects.create(user=self.sara, display_name="سارة")
        song = Song.objects.create(title="Song", artist="A", status="approved", submitted_by=self.sara)
        Review.objects.create(song=song, user=self.sara, rating=5)
        page = self.client.get(reverse("song_detail", args=[song.pk]))
        self.assertContains(page, '<strong dir="auto">سارة</strong><span class="handle" dir="ltr">@sara</span>', html=False)
        profile = self.client.get(reverse("public_profile", args=["sara"]))
        self.assertContains(profile, '<h1 dir="auto">سارة</h1>')
        self.assertContains(profile, "@sara")

    def test_without_a_display_name_the_username_is_shown_once(self):
        song = Song.objects.create(title="Song", artist="A", status="approved")
        Review.objects.create(song=song, user=self.omar, rating=4)
        page = self.client.get(reverse("song_detail", args=[song.pk]))
        self.assertContains(page, '<strong dir="auto">omar</strong>')
        self.assertNotContains(page, "@omar</span>")

    def test_saving_a_display_name(self):
        response = self.save_profile(display_name="  Sara M.  ")
        self.assertRedirects(response, reverse("public_profile", args=["sara"]))
        self.assertEqual(Profile.objects.get(user=self.sara).display_name, "Sara M.")

    def test_changing_to_a_free_username(self):
        response = self.save_profile(username="sara_m")
        self.assertRedirects(response, reverse("public_profile", args=["sara_m"]))
        self.sara.refresh_from_db()
        self.assertEqual(self.sara.username, "sara_m")
        self.assertEqual(self.client.get(reverse("public_profile", args=["sara"])).status_code, 404)

    def test_a_username_someone_has_is_refused_in_any_letter_case(self):
        for taken in ("omar", "OMAR"):
            response = self.save_profile(username=taken, display_name="New name")
            self.assertContains(response, "That username is taken")
            # The header keeps the real name while the form is shown again.
            self.assertContains(response, '<span class="hello" dir="auto">sara</span>')
        self.sara.refresh_from_db()
        self.assertEqual(self.sara.username, "sara")
        self.assertFalse(Profile.objects.filter(user=self.sara).exclude(display_name="").exists())

    def test_changing_only_the_letter_case_of_your_own_name(self):
        self.assertRedirects(self.save_profile(username="Sara"), reverse("public_profile", args=["Sara"]))

    def test_usernames_cannot_contain_an_at_sign(self):
        self.assertContains(self.save_profile(username="sa@ra"), "can&#x27;t contain @")
        self.assertContains(self.save_profile(username=".."), "at least one letter or digit")
        form = RegistrationForm(data={"username": "a@b", "password1": "a-long-passphrase-42",
                                      "password2": "a-long-passphrase-42"}, language="en")
        self.assertFalse(form.is_valid())

    def test_logged_out_visitors_cannot_rename(self):
        self.client.logout()
        self.client.post(reverse("profile_photo"), {"username": "hacked"})
        self.sara.refresh_from_db()
        self.assertEqual(self.sara.username, "sara")


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
class SongFormTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("sara", password="correct-horse-battery"))
        self.client.cookies["django_language"] = "en"

    def submit(self, **fields):
        return self.client.post(reverse("submit_song"), {"title": "T", "artist": "A", "genre": "بوب", **fields})

    def test_the_year_must_make_sense(self):
        for year in ("0", "1899", "3000"):
            self.assertContains(self.submit(year=year), "The year must be between 1900 and")
        self.assertRedirects(self.submit(year="1964"), reverse("home"))
        self.assertRedirects(self.submit(), reverse("home"))

    def test_image_errors_are_in_the_language_of_the_page(self):
        with override_settings(MAX_IMAGE_PIXELS=50):
            self.assertContains(self.submit(cover_image=png_upload()), "The image has too many pixels")
            self.client.cookies["django_language"] = "ar"
            self.assertContains(self.submit(cover_image=png_upload()), "أبعاد الصورة كبيرة")


@override_settings(SECURE_SSL_REDIRECT=False, MEDIA_ROOT=TEMP_MEDIA)
def contrast(one, other):
    """The WCAG contrast ratio of two #rrggbb colours."""
    def light(colour):
        channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue
    dark, bright = sorted([light(one), light(other)])
    return (bright + 0.05) / (dark + 0.05)


@override_settings(SECURE_SSL_REDIRECT=False)
class SleeveTests(TestCase):
    def setUp(self):
        self.client.cookies["django_language"] = "en"

    def add(self, title, **fields):
        return Song.objects.create(title=title, artist="A", status="approved", **fields)

    def test_the_crate_holds_the_chart_then_the_newest_without_repeats(self):
        rated = self.add("Rated")
        Review.objects.create(song=rated, user=get_user_model().objects.create_user("sara"), rating=5)
        start = timezone.now()
        for n in range(12):
            # Written out, because songs added in a row can get the same time from a slow clock.
            Song.objects.filter(pk=self.add(f"Song {n}").pk).update(created_at=start + timedelta(minutes=n))
        self.add("Pinned", featured=True)
        crate = [song.title for song in self.client.get(reverse("home")).context["crate"]]
        self.assertEqual(crate[:3], ["Pinned", "Rated", "Song 11"])
        self.assertEqual(len(crate), 10)
        self.assertEqual(len(set(crate)), 10)

    def test_a_search_goes_straight_to_its_results(self):
        self.add("Yellow", genre="روك")
        for query in ({"q": "yel"}, {"genre": "روك"}):
            page = self.client.get(reverse("home"), query)
            self.assertNotContains(page, "data-crate")
            self.assertContains(page, "1 song")

    def test_sleeve_details_are_escaped(self):
        song = self.add('"><script>x</script>', description="<b>story</b>")
        page = self.client.get(reverse("song_detail", args=[song.pk]))
        self.assertNotContains(page, "<script>x</script>")
        self.assertContains(page, 'data-story="&lt;b&gt;story&lt;/b&gt;"')

    def test_every_genre_has_colours_that_can_be_read(self):
        self.assertEqual(set(GENRE_LOOKS), {value for value, _ in GENRE_CHOICES})
        for genre, look in GENRE_LOOKS.items():
            self.assertGreater(contrast(look.ground, look.ink), 4.5, genre)
            self.assertGreater(contrast(look.room, "#ffffff"), 10, genre)

    def test_signing_in_shows_a_song_with_a_cover_and_a_story(self):
        self.add("No cover", description="A story")
        self.assertNotContains(self.client.get(reverse("login")), "auth-story")
        song = self.add("Yellow", description="My first concert")
        SongPreview.objects.create(song=song, art_url="https://is1-ssl.mzstatic.com/a/1000x1000bb.jpg", tone="#312614")
        page = self.client.get(reverse("login"))
        self.assertContains(page, "My first concert")
        self.assertContains(page, "--tone:#312614")
        self.assertContains(page, "/600x600bb.jpg")

    def test_a_listeners_own_picture_wins_over_the_records_cover(self):
        song = self.add("Yellow", cover_url="https://example.com/mine.jpg", genre="روك")
        SongPreview.objects.create(song=song, art_url="https://is1-ssl.mzstatic.com/a/1000x1000bb.jpg", tone="#312614")
        self.assertEqual((song.cover, song.tone), ("https://example.com/mine.jpg", GENRE_LOOKS["روك"].room))

    def test_the_rating_form_offers_five_stars_with_the_listeners_own_checked(self):
        user = get_user_model().objects.create_user("sara")
        song = self.add("Yellow")
        Review.objects.create(song=song, user=user, rating=4)
        self.client.force_login(user)
        page = self.client.get(reverse("song_detail", args=[song.pk]))
        self.assertContains(page, 'type="radio" name="rating"', count=5)
        self.assertRegex(page.content.decode(), r'name="rating" value="4"[^>]* checked')


def apple_result(title, artist, number=1, **extra):
    return {
        "trackName": title, "artistName": artist,
        "previewUrl": f"https://audio-ssl.itunes.apple.com/{number}.m4a",
        "trackViewUrl": f"https://music.apple.com/jo/album/x/1?i={number}", **extra,
    }


class PreviewMatchTests(SimpleTestCase):
    """Playing nothing is fine. Playing somebody else's song is not."""

    def match(self, title, artist, *results):
        found = best_match(title, artist, results)
        return found and found["trackName"]

    def test_arabic_names_match_their_latin_spelling(self):
        self.assertEqual(
            self.match("نسم علينا الهوى", "فيروز", apple_result("Nassam Alayna El Hawa", "Fairouz")), "Nassam Alayna El Hawa")
        self.assertEqual(self.match("أنت عمري", "أم كلثوم", apple_result("Anta Oumri", "Umm Kulthum")), "Anta Oumri")

    def test_other_songs_and_other_singers_do_not_match(self):
        self.assertIsNone(self.match("Nights", "Frank Ocean", apple_result("White Ferrari", "Frank Ocean")))
        self.assertIsNone(self.match("Nights", "Frank Ocean", apple_result("Nights", "Blond Piano")))
        self.assertIsNone(self.match("Yellow", "Coldplay", apple_result("Yell", "Coldplay")))
        self.assertIsNone(self.match("نسم علينا الهوى", "فيروز", apple_result("Ya Mayela", "Fairouz")))

    def test_the_original_wins_over_other_versions(self):
        self.assertEqual(self.match(
            "Yellow", "Coldplay", apple_result("Yellow (Live)", "Coldplay"), apple_result("Yellow", "Coldplay", 2)), "Yellow")

    def test_a_longer_artist_name_still_matches(self):
        self.assertEqual(
            self.match("Take Five", "Dave Brubeck", apple_result("Take Five", "The Dave Brubeck Quartet")), "Take Five")

    def test_only_apple_addresses_are_accepted(self):
        for url in ("http://audio-ssl.itunes.apple.com/1.m4a", "https://apple.com.evil.test/1.m4a", "javascript:alert(1)", None):
            self.assertIsNone(self.match("Yellow", "Coldplay", apple_result("Yellow", "Coldplay", previewUrl=url)), url)


@override_settings(SECURE_SSL_REDIRECT=False)
class PreviewPageTests(TestCase):
    def setUp(self):
        self.song = Song.objects.create(title="Yellow", artist="Coldplay", description="x", status="approved")
        self.url = reverse("song_preview", args=[self.song.pk])
        self.addCleanup(cache.clear)

    def test_found_once_then_remembered(self):
        with patch("music.previews._ask", return_value=[apple_result("Yellow", "Coldplay", 7)]) as ask:
            first, second = self.client.get(self.url).json(), self.client.get(self.url).json()
        self.assertEqual(first["audio"], "https://audio-ssl.itunes.apple.com/7.m4a")
        self.assertEqual(first, second)
        self.assertEqual(ask.call_count, 1)

    def test_a_missing_song_is_not_searched_again_on_every_visit(self):
        with patch("music.previews._ask", return_value=[]) as ask:
            self.assertEqual(self.client.get(self.url).json(), {"audio": "", "link": "", "cover": ""})
            asked = ask.call_count
            self.client.get(self.url)
        self.assertEqual(ask.call_count, asked)

    def test_when_apple_is_down_the_page_answers_and_tries_again_later(self):
        with patch("music.previews._ask", side_effect=URLError("down")), self.assertLogs("music.previews", "WARNING"):
            response = self.client.get(self.url)
        self.assertEqual(response.json()["audio"], "")
        self.assertNotIn("Cache-Control", response)
        self.assertFalse(SongPreview.objects.exists())

    def test_repeated_visits_do_not_keep_asking_while_apple_is_down(self):
        with patch("music.previews._ask", side_effect=URLError("down")) as ask, self.assertLogs("music.previews", "WARNING"):
            for _ in range(5):
                self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(ask.call_count, 1)
        cache.clear()  # a minute later
        with patch("music.previews._ask", return_value=[apple_result("Yellow", "Coldplay", 7)]):
            self.assertIn("7.m4a", self.client.get(self.url).json()["audio"])

    def test_a_cover_with_absurd_dimensions_does_not_break_the_page(self):
        found = apple_result("Yellow", "Coldplay", artworkUrl100="https://is1-ssl.mzstatic.com/a/100x100bb.jpg")
        with (patch("music.previews._ask", return_value=[found]), patch("music.previews.urlopen", return_value=io.BytesIO(b"")),
              patch("music.previews.Image.open", side_effect=Image.DecompressionBombError), self.assertLogs("music.previews", "WARNING")):
            self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_a_corrected_title_is_searched_again(self):
        with patch("music.previews._ask", return_value=[apple_result("Yellow", "Coldplay", 7), apple_result("Clocks", "Coldplay", 8)]):
            self.client.get(self.url)
            Song.objects.filter(pk=self.song.pk).update(title="Clocks")
            self.assertIn("8.m4a", self.client.get(self.url).json()["audio"])

    def test_a_link_from_the_admin_picks_the_song(self):
        SongPreview.objects.create(song=self.song, apple_url="https://music.apple.com/jo/album/x/1?i=55")
        with patch("music.previews._ask", return_value=[apple_result("Another name", "Coldplay", 55)]) as ask:
            self.assertIn("55.m4a", self.client.get(self.url).json()["audio"])
        self.assertEqual(ask.call_args.kwargs["id"], "55")

    def test_the_cover_is_kept_with_a_dark_colour_from_it(self):
        picture = io.BytesIO()
        Image.new("RGB", (100, 100), "#ffcc00").save(picture, "PNG")
        found = apple_result("Yellow", "Coldplay", artworkUrl100="https://is1-ssl.mzstatic.com/a/100x100bb.jpg")
        with patch("music.previews._ask", return_value=[found]), patch("music.previews.urlopen", return_value=io.BytesIO(picture.getvalue())):
            self.assertEqual(self.client.get(self.url).json()["cover"], "https://is1-ssl.mzstatic.com/a/1000x1000bb.jpg")
        self.song.refresh_from_db()
        self.assertGreater(contrast(self.song.tone, "#ffffff"), 10)
        self.assertContains(self.client.get(reverse("song_detail", args=[self.song.pk])), "/600x600bb.jpg")

    def test_a_cover_from_another_address_is_ignored(self):
        found = apple_result("Yellow", "Coldplay", artworkUrl100="https://evil.test/100x100bb.jpg")
        with patch("music.previews._ask", return_value=[found]), patch("music.previews.urlopen") as ask:
            self.assertEqual(self.client.get(self.url).json()["cover"], "")
        ask.assert_not_called()

    def test_every_page_colour_is_dark_enough_for_white_text(self):
        for colour in ("#ffffff", "#000000", "#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff", "#808080"):
            self.assertGreater(contrast(tone_of(Image.new("RGB", (100, 100), colour)), "#ffffff"), 9, colour)

    def test_unpublished_songs_have_no_preview(self):
        Song.objects.filter(pk=self.song.pk).update(status="pending")
        with patch("music.previews._ask") as ask:
            self.assertEqual(self.client.get(self.url).status_code, 404)
        ask.assert_not_called()

    def test_changing_the_link_in_the_admin_forgets_the_old_sound(self):
        preview = SongPreview.objects.create(
            song=self.song, audio_url="https://audio-ssl.itunes.apple.com/7.m4a", checked_at=timezone.now())
        self.client.force_login(get_user_model().objects.create_superuser("boss", password="x"))
        page = reverse("admin:music_song_change", args=[self.song.pk])
        form = self.client.get(page).context["adminform"].form
        data = {name: form[name].value() or "" for name in form.fields if name != "cover_image"}
        data.update({
            "preview-TOTAL_FORMS": 1, "preview-INITIAL_FORMS": 1, "preview-0-id": preview.pk, "preview-0-song": self.song.pk,
            "preview-0-apple_url": "https://music.apple.com/jo/album/x/1?i=9"})
        response = self.client.post(page, data)
        self.assertEqual(response.status_code, 302, response.context and response.context["errors"])
        preview.refresh_from_db()
        self.assertEqual((preview.audio_url, preview.checked_at), ("", None))


@override_settings(SECURE_SSL_REDIRECT=False)
class ReactionTests(TestCase):
    def setUp(self):
        self.song = Song.objects.create(title="Yellow", artist="Coldplay", description="x", status="approved")
        self.user = get_user_model().objects.create_user("lina", password="correct-horse-battery")
        self.url = reverse("react_to_song", args=[self.song.pk])

    def react(self, kind, **headers):
        return self.client.post(self.url, {"kind": kind}, headers=headers)

    def kinds(self):
        return list(self.song.reactions.values_list("user__username", "kind"))

    def test_choose_change_and_take_back(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.react("like"), reverse("song_detail", args=[self.song.pk]))
        self.assertEqual(self.kinds(), [("lina", "like")])
        self.react("meh")
        self.assertEqual(self.kinds(), [("lina", "meh")])
        self.react("meh")
        self.assertEqual(self.kinds(), [])

    def test_a_script_gets_everyones_counts_and_its_own_choice(self):
        other = get_user_model().objects.create_user("omar", password="correct-horse-battery")
        self.song.reactions.create(user=other, kind="ok")
        self.client.force_login(self.user)
        answer = self.react("ok", accept="application/json").json()["reactions"]
        self.assertEqual([item["kind"] for item in answer], ["like", "ok", "meh", "dislike"])
        self.assertEqual(answer[1], {"kind": "ok", "count": 2, "mine": True})
        self.assertEqual(answer[0], {"kind": "like", "count": 0, "mine": False})

    def test_what_is_refused(self):
        self.assertIn(reverse("login"), self.react("like").url)
        self.client.force_login(self.user)
        self.assertEqual(self.react("love").status_code, 400)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        Song.objects.filter(pk=self.song.pk).update(status="pending")
        self.assertEqual(self.react("like").status_code, 404)
        self.assertEqual(self.kinds(), [])

    def test_buttons_on_the_home_and_song_pages(self):
        self.song.reactions.create(user=self.user, kind="dislike")
        pages = [reverse("home"), reverse("song_detail", args=[self.song.pk])]
        for page in pages:
            response = self.client.get(page)
            self.assertNotContains(response, self.url)
            self.assertContains(response, f"{reverse('login')}?next={reverse('song_detail', args=[self.song.pk])}")
        self.client.force_login(self.user)
        for page in pages:
            response = self.client.get(page)
            self.assertContains(response, self.url)
            self.assertContains(response, 'aria-pressed="true"', count=1)

    def test_reactions_do_not_touch_the_star_average(self):
        self.song.reviews.create(user=self.user, rating=5)
        self.song.reactions.create(user=self.user, kind="dislike")
        self.assertEqual(self.client.get(reverse("song_detail", args=[self.song.pk])).context["song"].rating_avg, 5)

    def test_more_songs_need_no_more_queries(self):
        self.client.force_login(self.user)
        with CaptureQueriesContext(connection) as one_song:
            self.client.get(reverse("home"))
        for number in range(5):
            song = Song.objects.create(title=f"Song {number}", artist="A", status="approved", genre=self.song.genre)
            song.reactions.create(user=self.user, kind="like")
        with CaptureQueriesContext(connection) as six_songs:
            self.client.get(reverse("home"))
        self.assertEqual(len(one_song), len(six_songs))


@override_settings(SECURE_SSL_REDIRECT=False)
class ShareButtonTests(TestCase):
    def test_visitors_see_it_and_come_back_to_it_after_signing_up(self):
        submit = reverse("submit_song")
        self.assertContains(self.client.get(reverse("song_detail", args=[
            Song.objects.create(title="T", artist="A", status="approved").pk])), f'href="{submit}"', count=1)
        login = self.client.get(submit, follow=True)
        self.assertContains(login, f"{reverse('register')}?next={submit}")
        response = self.client.post(reverse("register"), {
            "username": "newcomer", "password1": "correct-horse-battery", "password2": "correct-horse-battery", "next": submit})
        self.assertRedirects(response, submit)

    def test_signing_up_never_leads_to_another_site(self):
        response = self.client.post(reverse("register") + "?next=https://evil.test/", {
            "username": "newcomer", "password1": "correct-horse-battery", "password2": "correct-horse-battery",
            "next": "//evil.test/"})
        self.assertRedirects(response, reverse("home"))
