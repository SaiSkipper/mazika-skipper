from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from .forms import SongSubmissionForm, ReviewForm, RegistrationForm, ProfilePhotoForm
from .models import Song, Profile


def home(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "")
    songs = Song.objects.filter(status="approved").annotate(rating_avg=Avg("reviews__rating"), review_count=Count("reviews"))
    if query:
        songs = songs.filter(Q(title__icontains=query) | Q(artist__icontains=query) | Q(genre__icontains=query))
    if genre:
        songs = songs.filter(genre=genre)
    genres = list(songs.order_by("genre").values_list("genre", flat=True).distinct())
    genre_sections = [{"genre": item, "songs": list(songs.filter(genre=item))} for item in genres]
    approved = Song.objects.filter(status="approved")
    # Every genre that has approved songs, unaffected by the current filter, for the genre dial.
    all_genres = list(approved.order_by("genre").values("genre").annotate(count=Count("id")))
    featured = approved.filter(featured=True).first() or approved.first()
    return render(request, "music/home.html", {
        "genre_sections": genre_sections, "genres": genres, "all_genres": all_genres,
        "selected_genre": genre, "query": query, "featured": featured,
    })


def song_detail(request, pk):
    song = get_object_or_404(Song.objects.filter(status="approved").annotate(rating_avg=Avg("reviews__rating")), pk=pk)
    reviews = song.reviews.select_related("user")
    form = ReviewForm(language=getattr(request, "LANGUAGE_CODE", "ar"))
    return render(request, "music/song_detail.html", {"song": song, "reviews": reviews, "form": form})


def register(request):
    if request.method == "POST":
        form = RegistrationForm(request.POST, request.FILES, language=getattr(request, "LANGUAGE_CODE", "ar"))
        if form.is_valid():
            user = form.save()
            Profile.objects.create(user=user, photo=form.cleaned_data.get("photo"))
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            if getattr(request, "LANGUAGE_CODE", "ar").startswith("en"):
                messages.success(request, "Welcome to Mooda! Your account is ready.")
            else:
                messages.success(request, "أهلًا فيك! صار عندك حساب.")
            return redirect("home")
    else:
        form = RegistrationForm(language=getattr(request, "LANGUAGE_CODE", "ar"))
    return render(request, "registration/register.html", {"form": form})


@login_required
def profile_photo(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    language = getattr(request, "LANGUAGE_CODE", "ar")
    if request.method == "POST":
        form = ProfilePhotoForm(request.POST, request.FILES, instance=profile, language=language)
        if form.is_valid():
            form.save()
            messages.success(request, "تم تحديث صورتك الشخصية." if not getattr(request, "LANGUAGE_CODE", "ar").startswith("en") else "Your profile photo was updated.")
            return redirect("profile_photo")
    else:
        form = ProfilePhotoForm(instance=profile, language=language)
    return render(request, "music/profile_photo.html", {"form": form, "profile": profile})


def public_profile(request, username):
    from django.contrib.auth import get_user_model

    user = get_object_or_404(get_user_model(), username=username)
    profile, _ = Profile.objects.get_or_create(user=user)
    songs = Song.objects.filter(submitted_by=user, status="approved")
    reviews = user.music_reviews.select_related("song")[:10]
    social_links = [
        ("Instagram", profile.instagram_url),
        ("TikTok", profile.tiktok_url),
        ("YouTube", profile.youtube_url),
        ("X", profile.x_url),
        (("موقع إلكتروني" if not getattr(request, "LANGUAGE_CODE", "ar").startswith("en") else "Website"), profile.website_url),
    ]
    return render(request, "music/public_profile.html", {
        "profile_user": user,
        "profile": profile,
        "social_links": [(label, url) for label, url in social_links if url],
        "songs": songs,
        "reviews": reviews,
    })


@login_required
def submit_song(request):
    language = getattr(request, "LANGUAGE_CODE", "ar")
    if request.method == "POST":
        form = SongSubmissionForm(request.POST, request.FILES, language=language)
        if form.is_valid():
            song = form.save(commit=False)
            song.submitted_by = request.user
            song.status = "pending"
            song.save()
            if language.startswith("en"):
                messages.success(request, "Your song request was sent. It will appear after moderator approval.")
            else:
                messages.success(request, "وصل طلبك! رح تظهر الأغنية بعد مراجعة المشرف وموافقته.")
            return redirect("home")
    else:
        form = SongSubmissionForm(language=language)
    return render(request, "music/submit_song.html", {"form": form})


@login_required
def add_review(request, pk):
    song = get_object_or_404(Song, pk=pk, status="approved")
    if request.method == "POST":
        form = ReviewForm(request.POST)
        if form.is_valid():
            review, created = song.reviews.update_or_create(user=request.user, defaults=form.cleaned_data)
            messages.success(request, "تم حفظ تقييمك 🎧")
    return redirect("song_detail", pk=song.pk)
