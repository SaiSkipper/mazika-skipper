from django.core.management.base import BaseCommand
from music.models import Song


SONGS = [
    {"title": "نسم علينا الهوى", "artist": "فيروز", "year": 1967, "genre": "طرب عربي", "description": "أغنية تحمل أجواء الشوق والحنين بصوت فيروز.", "featured": True},
    {"title": "أنت عمري", "artist": "أم كلثوم", "year": 1964, "genre": "طرب عربي", "description": "من الأغاني العربية الكلاسيكية التي ما زالت قريبة من المستمعين.", "featured": True},
    {"title": "Perfect", "artist": "Ed Sheeran", "year": 2017, "genre": "بوب", "description": "أغنية رومانسية هادئة من ألبوم Divide.", "featured": False},
    {"title": "Yellow", "artist": "Coldplay", "year": 2000, "genre": "روك", "description": "أغنية روك بديلة أصبحت من أشهر أعمال الفرقة.", "featured": False},
    {"title": "cardigan", "artist": "Taylor Swift", "year": 2020, "genre": "إندي بوب", "description": "أغنية تحكي قصة حب وذكريات بأسلوب سردي هادئ.", "featured": False},
]


class Command(BaseCommand):
    help = "Add a small set of example songs to the database."

    def handle(self, *args, **options):
        added = 0
        for song in SONGS:
            _, created = Song.objects.get_or_create(title=song["title"], artist=song["artist"], defaults=song)
            added += int(created)
        self.stdout.write(self.style.SUCCESS(f"Added {added} sample songs."))
