from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm, UsernameField
from django.utils import timezone

from .models import GENRE_CHOICES, GENRE_EN, Profile, Review, ReviewReply, Song
from .text import in_language

FIRST_YEAR = 1900


def validate_uploaded_image(image):
    """Size and dimension limits shared by every image upload."""
    if not image:
        return image
    if image.size > settings.MAX_IMAGE_UPLOAD_BYTES:
        raise forms.ValidationError(in_language("حجم الصورة لازم يكون أقل من 8 ميغابايت.", "The image must be smaller than 8 MB."))
    # Set by ImageField when it has just checked a new upload; absent for an
    # unchanged existing file.
    pil_image = getattr(image, "image", None)
    if pil_image is not None and pil_image.width * pil_image.height > settings.MAX_IMAGE_PIXELS:
        raise forms.ValidationError(in_language("أبعاد الصورة كبيرة كتير.", "The image has too many pixels. Try a smaller one."))
    return image


class SongSubmissionForm(forms.ModelForm):
    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["year"].widget.attrs.update({"min": FIRST_YEAR, "max": timezone.localdate().year + 1})
        if str(language).startswith("en"):
            self.fields["title"].label = "Song title"
            self.fields["artist"].label = "Artist"
            self.fields["year"].label = "Release year"
            self.fields["genre"].label = "Music genre"
            self.fields["cover_image"].label = "Song image"
            self.fields["song_url"].label = "Song link (Spotify, YouTube, etc.)"
            self.fields["description"].label = "Why do you love this song?"
            self.fields["genre"].choices = [(value, GENRE_EN.get(value, label)) for value, label in GENRE_CHOICES]
            for field, hint in {
                "title": "Song title", "artist": "Artist's name", "year": "Release year",
                "description": "Share its story, or what makes this song special...",
            }.items():
                self.fields[field].widget.attrs["placeholder"] = hint

    class Meta:
        model = Song
        fields = ["title", "artist", "year", "genre", "cover_image", "song_url", "description"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "اسم الأغنية"}),
            "artist": forms.TextInput(attrs={"placeholder": "اسم الفنان"}),
            "year": forms.NumberInput(attrs={"placeholder": "سنة الإصدار"}),
            "description": forms.Textarea(attrs={"rows": 6, "placeholder": "احكِ لنا عن الأغنية وليش بتحبها..."}),
            "cover_image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "song_url": forms.URLInput(attrs={"placeholder": "https://open.spotify.com/track/...", "dir": "ltr"}),
        }

    def clean_year(self):
        # The limits on the field itself only help honest browsers. Next year is fine: albums get announced early.
        year, last = self.cleaned_data.get("year"), timezone.localdate().year + 1
        if year is not None and not FIRST_YEAR <= year <= last:
            raise forms.ValidationError(in_language(f"السنة لازم تكون بين {FIRST_YEAR} و {last}.",
                                                    f"The year must be between {FIRST_YEAR} and {last}."))
        return year

    def clean_cover_image(self):
        image = self.cleaned_data.get("cover_image")
        return validate_uploaded_image(image)


class ReviewForm(forms.ModelForm):
    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rating"].required = True  # this form is the rating; comments use CommentForm
        if str(language).startswith("en"):
            self.fields["comment"].widget.attrs["placeholder"] = "What do you think of it?"
            self.fields["rating"].label = "Your rating"
            self.fields["comment"].label = "Your review"

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        widgets = {
            "rating": forms.RadioSelect(choices=[(i, f"{i} / 5") for i in range(1, 6)]),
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


def check_username(username, english, exclude_pk=None):
    """Rules every username follows, on sign-up and when it is changed.

    "@" starts a mention, so it is not allowed inside a name, and names are
    unique regardless of letter case so that "@Sara" can only mean one person.
    A name of dots alone has no profile page: browsers read /users/../ as /."""
    if "@" in username:
        raise forms.ValidationError("A username can't contain @." if english else "اسم المستخدم ما بصير يكون فيه @.")
    if not any(character.isalnum() for character in username):
        raise forms.ValidationError("A username needs at least one letter or digit." if english
                                    else "اسم المستخدم لازم يكون فيه حرف أو رقم على الأقل.")
    taken = get_user_model().objects.filter(username__iexact=username).exclude(pk=exclude_pk)
    if taken.exists():
        raise forms.ValidationError("That username is taken. Try another." if english
                                    else "اسم المستخدم هاد مأخوذ، جرّب اسم ثاني.")
    return username


class RegistrationForm(UserCreationForm):
    photo = forms.ImageField(required=False, label="الصورة الشخصية", widget=forms.ClearableFileInput(attrs={"accept": "image/*"}))

    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.english = str(language).startswith("en")
        if self.english:
            self.fields["photo"].label = "Profile photo (optional)"

    def clean_username(self):
        username = super().clean_username()  # None when Django has already found the name taken
        return check_username(username, self.english) if username else username

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        return validate_uploaded_image(photo)


class UsernameForm(forms.ModelForm):
    """Change your username, if nobody else has it."""

    class Meta:
        model = get_user_model()
        fields = ["username"]
        field_classes = {"username": UsernameField}

    def __init__(self, *args, language="ar", **kwargs):
        super().__init__(*args, **kwargs)
        self.english = str(language).startswith("en")
        field = self.fields["username"]
        field.label = "Username" if self.english else "اسم المستخدم"
        field.help_text = ("Letters, digits and . + - _ only. Your profile link and @mentions use it."
                           if self.english else "حروف وأرقام و . + - _ بس. رابط صفحتك والمنشن بيستخدموه.")
        field.widget.attrs.update({"dir": "ltr", "autocomplete": "username"})

    def clean_username(self):
        return check_username(self.cleaned_data["username"], self.english, exclude_pk=self.instance.pk)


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
            self.fields["display_name"].label = "Display name"
            self.fields["display_name"].help_text = "The name people see. Leave it empty to show your username."
        else:
            self.fields["display_name"].label = "الاسم الظاهر"
            self.fields["display_name"].help_text = "الاسم اللي بيشوفه الناس. إذا تركته فاضي بيظهر اسم المستخدم."
            self.fields["photo"].widget.clear_checkbox_label = "حذف الصورة"

    class Meta:
        model = Profile
        fields = ["display_name", "photo", "bio", "instagram_url", "tiktok_url", "youtube_url", "x_url", "website_url"]
        widgets = {
            "display_name": forms.TextInput(attrs={"dir": "auto", "autocomplete": "nickname"}),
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
