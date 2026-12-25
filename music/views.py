from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Prefetch, Q, prefetch_related_objects
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .forms import (
    CommentForm,
    ProfilePhotoForm,
    RegistrationForm,
    ReplyForm,
    ReviewForm,
    SongSubmissionForm,
    UsernameForm,
)
from .mentions import find_accounts, mentioned_names
from .models import REACTIONS, Profile, Review, ReviewReply, Song
from .previews import preview_for
from .reactions import add_reactions, react

SONGS_PER_PAGE = 12
CHART_SIZE = 5
CRATE_SIZE = 10


def _language(request):
    return getattr(request, "LANGUAGE_CODE", "ar")


def _text(request, arabic, english):
    """Pick the message for the visitor's language."""
    return english if _language(request).startswith("en") else arabic


def home(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "")
    songs = Song.objects.filter(status="approved").annotate(rating_avg=Avg("reviews__rating"))
    if query:
        songs = songs.filter(Q(title__icontains=query) | Q(artist__icontains=query) | Q(genre__icontains=query))
    if genre:
        songs = songs.filter(genre=genre)
    # The rating annotation drops the model's default ordering, so it is restated for stable pages.
    songs = songs.select_related("submitted_by", "preview").order_by(*Song._meta.ordering)
    page = Paginator(songs, SONGS_PER_PAGE).get_page(request.GET.get("page"))
    approved = Song.objects.filter(status="approved")
    # Every genre that has approved songs, unaffected by the current filter, for the genre tabs.
    all_genres = list(approved.order_by("genre").values("genre").annotate(count=Count("id")))
    pinned, top_rated = top_chart(approved)
    # The crate and the chart open the home page; a search or a genre goes straight to its results.
    browsing = not query and not genre
    crate = fill_crate(approved, pinned + top_rated) if browsing else []
    songs_here = list(page.object_list)
    add_reactions(crate + songs_here, request.user)
    return render(request, "music/home.html", {
        "crate": crate, "browsing": browsing,
        "songs": songs_here, "page": page, "all_genres": all_genres,
        "selected_genre": genre, "query": query, "pinned": pinned, "top_rated": top_rated,
    })


def top_chart(approved):
    """The home page chart: songs a moderator pinned come first, then the
    best-rated songs fill the rest. A song needs at least one rating to rank,
    and ties go to the song more listeners rated."""
    # Count counts ratings only: comments without stars have no rating.
    songs = approved.annotate(rating_avg=Avg("reviews__rating"), review_count=Count("reviews__rating")).select_related("preview")
    pinned = list(songs.filter(featured=True).order_by("-created_at")[:CHART_SIZE])
    top_rated = list(
        songs.filter(featured=False, review_count__gt=0)
        .order_by("-rating_avg", "-review_count", "title")[:CHART_SIZE - len(pinned)]
    )
    return pinned, top_rated


def fill_crate(approved, chart):
    """The songs to flick through at the top of the home page: the chart, then the newest."""
    room = CRATE_SIZE - len(chart)
    newest = approved.exclude(pk__in=[song.pk for song in chart]).select_related("preview").order_by("-created_at", "title")[:room]
    crate = chart + list(newest)
    prefetch_related_objects(crate, "submitted_by__profile")
    return crate


def song_detail(request, pk):
    song = get_object_or_404(Song.objects.filter(status="approved").annotate(rating_avg=Avg("reviews__rating")), pk=pk)
    replies = ReviewReply.objects.select_related("user", "user__profile")
    reviews = song.reviews.select_related("user", "user__profile").prefetch_related(Prefetch("replies", queryset=replies))
    # Which @names on the page belong to real accounts, found in one query.
    names = set()
    for review in reviews:
        names |= mentioned_names(review.comment)
        for reply in review.replies.all():
            names |= mentioned_names(reply.text)
    known_names = find_accounts(names)
    # A listener who already rated the song sees their rating, ready to change.
    own_review = (reviews.filter(user=request.user, rating__isnull=False).first()
                  if request.user.is_authenticated else None)
    form = ReviewForm(instance=own_review, language=_language(request))
    add_reactions([song], request.user)
    return render(request, "music/song_detail.html", {
        "song": song, "reviews": reviews, "form": form, "own_review": own_review, "known_names": known_names,
    })


@require_GET
def song_preview(request, pk):
    """Where to hear 30 seconds of a published song. Empty strings when Apple doesn't have it."""
    preview = preview_for(get_object_or_404(Song, pk=pk, status="approved"))
    response = JsonResponse({
        "audio": preview.audio_url, "link": preview.apple_url if preview.audio_url else "", "cover": preview.art_url})
    if preview.checked_at:
        response["Cache-Control"] = "public, max-age=3600"
    return response


@login_required
@require_POST
def react_to_song(request, pk):
    song = get_object_or_404(Song, pk=pk, status="approved")
    kind = request.POST.get("kind")
    if kind not in {reaction[0] for reaction in REACTIONS}:
        return HttpResponseBadRequest("Unknown reaction.")
    react(song, request.user, kind)
    if request.headers.get("Accept") == "application/json":
        add_reactions([song], request.user)
        return JsonResponse({"reactions": [
            {"kind": item["kind"], "count": item["count"], "mine": item["mine"]} for item in song.reaction_row]})
    return redirect("song_detail", pk=song.pk)


def _next_page(request):
    """Where the visitor was heading before they had to sign up, if it is a page of this site."""
    url = request.POST.get("next") or request.GET.get("next") or ""
    safe = url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    return url if safe else ""


def register(request):
    next_page = _next_page(request)
    if request.method == "POST":
        form = RegistrationForm(request.POST, request.FILES, language=_language(request))
        if form.is_valid():
            user = form.save()
            Profile.objects.create(user=user, photo=form.cleaned_data.get("photo"))
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, _text(request, "أهلًا فيك! صار عندك حساب.", "Welcome to Mazika Skipper! Your account is ready."))
            return redirect(next_page or "home")
    else:
        form = RegistrationForm(language=_language(request))
    return render(request, "registration/register.html", {"form": form, "next": next_page})


@login_required
def profile_photo(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    language = _language(request)
    if request.method == "POST":
        name_form = UsernameForm(request.POST, instance=request.user, language=language)
        form = ProfilePhotoForm(request.POST, request.FILES, instance=profile, language=language)
        if name_form.is_valid() and form.is_valid():
            name_form.save()
            form.save()
            messages.success(request, _text(request, "انحفظ ملفك الشخصي.", "Your profile was saved."))
            return redirect("public_profile", username=request.user.username)
        # A rejected username must not change the name in the header while the form is shown again.
        request.user.refresh_from_db(fields=["username"])
    else:
        name_form = UsernameForm(instance=request.user, language=language)
        form = ProfilePhotoForm(instance=profile, language=language)
    return render(request, "music/profile_photo.html", {"name_form": name_form, "form": form, "profile": profile})


def public_profile(request, username):
    user = get_object_or_404(get_user_model(), username=username)
    # Visiting a page never writes to the database: a user without a profile
    # yet is shown with an empty one.
    profile = Profile.objects.filter(user=user).first() or Profile(user=user)
    is_owner = request.user == user
    songs = Song.objects.filter(submitted_by=user).select_related("preview")
    if not is_owner:
        # Visitors see published songs only; the owner also sees their requests
        # that are waiting for review or were turned down.
        songs = songs.filter(status="approved")
    reviews = Review.objects.filter(user=user, song__status="approved", rating__isnull=False).select_related("song__preview")[:10]
    social_links = [
        ("Instagram", profile.instagram_url),
        ("TikTok", profile.tiktok_url),
        ("YouTube", profile.youtube_url),
        ("X", profile.x_url),
        (_text(request, "موقع إلكتروني", "Website"), profile.website_url),
    ]
    return render(request, "music/public_profile.html", {
        "profile_user": user,
        "profile": profile,
        "is_owner": is_owner,
        "social_links": [(label, url) for label, url in social_links if url],
        "songs": songs,
        "reviews": reviews,
    })


@login_required
def submit_song(request):
    if request.method == "POST":
        form = SongSubmissionForm(request.POST, request.FILES, language=_language(request))
        if form.is_valid():
            song = form.save(commit=False)
            song.submitted_by = request.user
            song.status = "pending"
            song.save()
            messages.success(request, _text(
                request,
                "وصل طلبك! رح تظهر الأغنية بعد مراجعة المشرف وموافقته. بتقدر تتابع حالته من ملفك الشخصي.",
                "Your song request was sent. It will appear after moderator approval; you can follow it on your profile.",
            ))
            return redirect("home")
    else:
        form = SongSubmissionForm(language=_language(request))
    return render(request, "music/submit_song.html", {"form": form})


@login_required
@require_POST
def add_review(request, pk):
    song = get_object_or_404(Song, pk=pk, status="approved")
    form = ReviewForm(request.POST, language=_language(request))
    if form.is_valid():
        # Updates the listener's rating, never one of their comments.
        song.reviews.update_or_create(user=request.user, rating__isnull=False, defaults=form.cleaned_data)
        messages.success(request, _text(request, "انحفظ تقييمك.", "Your rating was saved."))
    else:
        messages.error(request, _text(request, "ما انحفظ تقييمك. اختر تقييمًا من 1 إلى 5، وخلّي رأيك أقل من 500 حرف.", "Your rating was not saved. Choose 1 to 5 and keep your review under 500 characters."))
    return redirect("song_detail", pk=song.pk)


@login_required
@require_POST
def add_comment(request, pk):
    """A comment without stars. Listeners can post as many as they like."""
    song = get_object_or_404(Song, pk=pk, status="approved")
    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, _text(request, "ما انحفظ تعليقك. اكتب تعليق أقل من 500 حرف.",
                                      "Your comment was not saved. Write up to 500 characters."))
        return _song_anchor(song.pk, "reviews-title")
    comment = form.save(commit=False)
    comment.song, comment.user = song, request.user
    comment.save()
    messages.success(request, _text(request, "انحفظ تعليقك.", "Your comment was posted."))
    return _song_anchor(song.pk, f"review-{comment.pk}")


@login_required
@require_POST
def delete_comment(request, pk):
    # Only comments can be deleted here; a rating is changed from the rating form.
    comment = get_object_or_404(Review, pk=pk, rating__isnull=True)
    if comment.user != request.user and not request.user.has_perm("music.delete_review"):
        raise PermissionDenied
    song_id = comment.song_id
    comment.delete()
    messages.success(request, _text(request, "انحذف التعليق.", "The comment was deleted."))
    return _song_anchor(song_id, "reviews-title")


def _song_anchor(song_id, anchor):
    return redirect(f"{reverse('song_detail', args=[song_id])}#{anchor}")


@login_required
@require_POST
def add_reply(request, pk):
    review = get_object_or_404(Review, pk=pk, song__status="approved")
    form = ReplyForm(request.POST)
    if not form.is_valid():
        messages.error(request, _text(request, "ما انحفظ ردّك. اكتب ردّ أقل من 500 حرف.",
                                      "Your reply was not saved. Write up to 500 characters."))
        return _song_anchor(review.song_id, f"review-{review.pk}")
    reply = form.save(commit=False)
    reply.review, reply.user = review, request.user
    reply.save()
    messages.success(request, _text(request, "انحفظ ردّك.", "Your reply was posted."))
    return _song_anchor(review.song_id, f"reply-{reply.pk}")


@login_required
@require_POST
def delete_reply(request, pk):
    reply = get_object_or_404(ReviewReply.objects.select_related("review"), pk=pk)
    # The author can take back their reply; moderators can remove any.
    if reply.user != request.user and not request.user.has_perm("music.delete_reviewreply"):
        raise PermissionDenied
    review = reply.review
    reply.delete()
    messages.success(request, _text(request, "انحذف الرد.", "The reply was deleted."))
    return _song_anchor(review.song_id, f"review-{review.pk}")
