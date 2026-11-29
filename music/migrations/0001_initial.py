# Generated for the initial Mooda data model.
import django.core.validators
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Album",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=120, verbose_name="اسم الألبوم")),
                ("artist", models.CharField(max_length=120, verbose_name="الفنان")),
                ("year", models.PositiveSmallIntegerField(blank=True, null=True, verbose_name="سنة الإصدار")),
                ("genre", models.CharField(default="متنوع", max_length=60, verbose_name="النوع الموسيقي")),
                ("cover_url", models.URLField(blank=True, verbose_name="رابط الغلاف")),
                ("description", models.TextField(blank=True, verbose_name="نبذة")),
                ("featured", models.BooleanField(default=False, verbose_name="مميز")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"verbose_name": "ألبوم", "verbose_name_plural": "الألبومات", "ordering": ["-featured", "-created_at", "title"]},
        ),
        migrations.CreateModel(
            name="Review",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("rating", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)], verbose_name="التقييم")),
                ("comment", models.TextField(blank=True, max_length=500, verbose_name="رأيك")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("album", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reviews", to="music.album", verbose_name="الألبوم")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="music_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "مراجعة", "verbose_name_plural": "المراجعات", "ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(model_name="review", constraint=models.UniqueConstraint(fields=("album", "user"), name="one_review_per_user_album")),
    ]
