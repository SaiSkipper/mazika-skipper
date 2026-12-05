from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from .models import Song, GENRE_CHOICES, GENRE_EN, Review, ReviewReply, Profile


def validate_uploaded_image(image):
    """Size and dimension limits shared by every image upload."""
    if not image:
        return image
    if image.size > settings.MAX_IMAGE_UPLOAD_BYTES:
        raise forms.ValidationError("حجم الصورة يجب أن يكون أقل من 8 ميغابايت.")
    # Set by ImageField when it has just checked a new upload; absent for an
    # unchanged existing file.
    pil_image = getattr(image, "image", None)
    if pil_image is not None and pil_image.width * pil_image.height > settings.MAX_IMAGE_PIXELS:
        raise forms.ValidationError("أبعاد الصورة كبيرة جدًا.")
    return image


class SongSubmissionForm(forms.ModelForm):
    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        if str(language).startswith("en"):
            self.fields["title"].label = "Song title"
            self.fields["artist"].label = "Artist"
            self.fields["year"].label = "Release year"
            self.fields["genre"].label = "Music genre"
            self.fields["cover_image"].label = "Song image"
            self.fields["song_url"].label = "Song link (Spotify, YouTube, etc.)"
            self.fields["description"].label = "Why do you love this song?"
            self.fields["genre"].choices = [(value, GENRE_EN.get(value, label)) for value, label in GENRE_CHOICES]
            self.fields["description"].widget.attrs["placeholder"] = "Share its story, lyrics, or what makes this song special..."

    class Meta:
        model = Song
        fields = ["title", "artist", "year", "genre", "cover_image", "song_url", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "اسم الأغنية"}),
            "artist": forms.TextInput(attrs={"placeholder": "اسم الفنان"}),
            "year": forms.NumberInput(attrs={"min": 1900, "max": 2100, "placeholder": "سنة الإصدار"}),
            "description": forms.Textarea(attrs={"rows": 6, "placeholder": "احكِ لنا عن الأغنية وليش بتحبها..."}),
            "cover_image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "song_url": forms.URLInput(attrs={"placeholder": "https://open.spotify.com/track/...", "dir": "ltr"}),
        }

    def clean_cover_image(self):
        image = self.cleaned_data.get("cover_image")
        return validate_uploaded_image(image)


class ReviewForm(forms.ModelForm):
    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rating"].required = True  # this form is the rating; comments use CommentForm
        if str(language).startswith("en"):
            self.fields["rating"].label = "Your rating"
            self.fields["comment"].label = "Your review"

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {
            "rating": forms.Select(choices=[(i, f"{i} / 5") for i in range(5, 0, -1)]),
            "comment": forms.Textarea(attrs={"rows": 3, "placeholder": "شو رأيك بالأغنية؟"}),
        }


class CommentForm(forms.ModelForm):
    """A comment on a song without stars. The song page writes the form itself."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["comment"].required = True

    class Meta:
        model = Review
        fields = ["comment"]


class ReplyForm(forms.ModelForm):
    """Checks a reply. The song page writes its own small form under each rating."""

    class Meta:
        model = ReviewReply
        fields = ["text"]


class RegistrationForm(UserCreationForm):
    photo = forms.ImageField(required=False, label="الصورة الشخصية", widget=forms.ClearableFileInput(attrs={"accept": "image/*"}))

    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        if str(language).startswith("en"):
            self.fields["photo"].label = "Profile photo (optional)"

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        return validate_uploaded_image(photo)


class ProfilePhotoForm(forms.ModelForm):
    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bio"].widget.attrs.update({"rows": 4, "placeholder": "اكتب نبذة قصيرة عنك..."})
        for field in ("instagram_url", "tiktok_url", "youtube_url", "x_url", "website_url"):
            self.fields[field].widget.attrs["dir"] = "ltr"
            self.fields[field].widget.attrs["placeholder"] = "https://..."
        if str(language).startswith("en"):
            self.fields["photo"].label = "Profile photo"
            self.fields["photo"].widget.clear_checkbox_label = "Remove photo"
            self.fields["bio"].label = "About me"
            self.fields["bio"].widget.attrs["placeholder"] = "Write a short introduction..."
            self.fields["website_url"].label = "Website"
        else:
            self.fields["photo"].widget.clear_checkbox_label = "حذف الصورة"

    class Meta:
        model = Profile
        fields = ["photo", "bio", "instagram_url", "tiktok_url", "youtube_url", "x_url", "website_url"]
        widgets = {
            "photo": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "bio": forms.Textarea(attrs={"rows": 4}),
            "instagram_url": forms.URLInput(),
            "tiktok_url": forms.URLInput(),
            "youtube_url": forms.URLInput(),
            "x_url": forms.URLInput(),
            "website_url": forms.URLInput(),
        }

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        return validate_uploaded_image(photo)

    def save(self, commit=True):
        old_photo = self.instance.photo
        profile = super().save(commit=commit)
        if commit and old_photo and (not profile.photo or old_photo.name != profile.photo.name):
            old_photo.delete(save=False)
        return profile
