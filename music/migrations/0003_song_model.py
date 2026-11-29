from django.db import migrations, models
from django.conf import settings
import django.db.models.deletion


def rename_album_permissions(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    content_type = ContentType.objects.filter(app_label="music", model="album").first()
    if content_type:
        content_type.model = "song"
        content_type.save(update_fields=["model"])
        for permission in Permission.objects.filter(content_type=content_type):
            if "album" in permission.codename:
                permission.codename = permission.codename.replace("album", "song")
                permission.name = permission.name.replace("album", "song").replace("Album", "Song")
                permission.save(update_fields=["codename", "name"])


class Migration(migrations.Migration):
    dependencies = [
        ("music", "0002_album_cover_image_album_reviewed_at_and_more"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="review",
            name="one_review_per_user_album",
        ),
        migrations.RenameModel(
            old_name="Album",
            new_name="Song",
        ),
        migrations.RenameField(
            model_name="review",
            old_name="album",
            new_name="song",
        ),
        migrations.AlterField(
            model_name="song",
            name="title",
            field=models.CharField(max_length=120, verbose_name="اسم الأغنية"),
        ),
        migrations.AlterField(
            model_name="song",
            name="cover_url",
            field=models.URLField(blank=True, verbose_name="رابط صورة الأغنية"),
        ),
        migrations.AlterField(
            model_name="song",
            name="cover_image",
            field=models.ImageField(blank=True, upload_to="song_covers/%Y/%m/", verbose_name="صورة الأغنية"),
        ),
        migrations.AlterField(
            model_name="song",
            name="submitted_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="song_submissions", to=settings.AUTH_USER_MODEL, verbose_name="مقدم الطلب"),
        ),
        migrations.AlterField(
            model_name="song",
            name="reviewed_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reviewed_songs", to=settings.AUTH_USER_MODEL, verbose_name="راجع الطلب"),
        ),
        migrations.AlterModelOptions(
            name="song",
            options={"ordering": ["-featured", "-created_at", "title"], "verbose_name": "أغنية", "verbose_name_plural": "الأغاني"},
        ),
        migrations.AlterField(
            model_name="review",
            name="song",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reviews", to="music.song", verbose_name="الأغنية"),
        ),
        migrations.AddConstraint(
            model_name="review",
            constraint=models.UniqueConstraint(fields=("song", "user"), name="one_review_per_user_song"),
        ),
        migrations.RunPython(rename_album_permissions, migrations.RunPython.noop),
    ]
