"""Fill a development database with listeners, songs and ratings to try the site with.

    python manage.py seed_demo

Running it again adds only what is missing. Demo accounts share one password,
so the command refuses to run with DEBUG off unless --force is given.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from music.models import Profile, Review, ReviewReply, Song, SongPreview, SongReaction

DEMO_PASSWORD = "listen-to-the-story"

# username: (display name, bio)
LISTENERS = {
    "lina": ("لينا", "بحب الطرب القديم وأغاني الصبح مع القهوة."),
    "omar": ("Omar K.", "Jazz on weekdays, rock on weekends."),
    "sara": ("سارة", "بجمع أغاني الإندي العربي من أيام الجامعة."),
}

# (title, artist, year, genre, shared by, story)
SONGS = [
    ("نسم علينا الهوى", "فيروز", 1967, "طرب عربي", "lina",
     "كل صيف بالسيارة على طريق الضيعة، كانت أمي تشغّلها أول ما نطلع من المدينة. لهلأ بس أسمعها بشم ريحة التين."),
    ("أنت عمري", "أم كلثوم", 1964, "طرب عربي", "lina",
     "سمعتها كاملة أول مرة مع جدي، ساعة إلا ربع وهو ساكت. فهمت بعدها ليش الناس كانت تستنى أول خميس من الشهر."),
    ("لما بدا يتثنى", "فيروز", 1960, "طرب عربي", "sara",
     "موشح عمره مئات السنين وبيضل جديد. بحب كيف بيبلش هادي وبيكبر شوي شوي."),
    ("عالبال", "مشروع ليلى", 2013, "إندي عربي", "sara",
     "كانت أول حفلة إلي برا البيت. كلنا كنا نغني بصوت عالي وما حدا كان عارف الكلمات منيح."),
    ("Take Five", "Dave Brubeck", 1959, "جاز", "omar",
     "The 5/4 rhythm felt wrong the first time and perfect by the third. It taught me to listen to drums."),
    ("So What", "Miles Davis", 1959, "جاز", "omar",
     "Two chords and endless room. I play it whenever I need to think something through."),
    ("Yellow", "Coldplay", 2000, "روك", "omar",
     "The song that got me to pick up a guitar. Still the first thing I play when I tune it."),
    ("Bohemian Rhapsody", "Queen", 1975, "روك", "sara",
     "ست دقايق وكل دقيقة أغنية لحالها. حفظناها كلنا بالمدرسة ونغنيها بالباص."),
    ("Clocks", "Coldplay", 2002, "روك", "lina",
     "البيانو بأولها بيصحّيني أحسن من المنبه."),
    ("Perfect", "Ed Sheeran", 2017, "بوب", "lina",
     "رقصة أول عرس حضرته لصاحبتي. من يومها صارت أغنيتها."),
    ("Blinding Lights", "The Weeknd", 2019, "بوب", "omar",
     "Night drives in the city, windows down. It sounds like the eighties and like right now."),
    ("Nights", "Frank Ocean", 2016, "إندي بوب", "sara",
     "الأغنية بتنقسم بالنص لأغنيتين، وكل مرة بستنى هديك اللحظة."),
    ("Midnight City", "M83", 2011, "إلكتروني", "omar",
     "That saxophone at the end. Worth waiting four minutes for."),
    ("Strobe", "deadmau5", 2009, "إلكتروني", "sara",
     "عشر دقايق بتبني حالها ببطء. أحسن أغنية للدراسة بالليل."),
]

# (song title, listener, rating, comment)
RATINGS = [
    ("نسم علينا الهوى", "sara", 5, "بتذكرني بالصيف."),
    ("نسم علينا الهوى", "omar", 4, "Beautiful voice, even without understanding every word."),
    ("أنت عمري", "sara", 5, ""),
    ("عالبال", "lina", 4, "حماس الحفلات كله بأغنية."),
    ("Take Five", "lina", 5, "صرت أعدّ للخمسة مع الطبل."),
    ("Yellow", "lina", 4, "حلوة كتير."),
    ("Yellow", "sara", 3, ""),
    ("Bohemian Rhapsody", "omar", 5, "Still unbeatable."),
    ("Midnight City", "lina", 4, ""),
    ("Nights", "omar", 5, "That switch halfway through."),
    ("Blinding Lights", "sara", 4, "ما بتنمل."),
]

# Comments without stars: (song title, listener, comment)
COMMENTS = [
    ("Take Five", "omar", "Tip: listen for the drum solo in the middle, Joe Morello plays it in 5/4 the whole way."),
    ("Take Five", "omar", "Also try the live version from 1963."),
    ("عالبال", "lina", "مين كان بحفلة 2013؟"),
]

# (song title, whose rating, who replies, reply)
REPLIES = [
    ("Yellow", "sara", "lina", "بس ليش 3؟ الكورس لحاله بيستاهل أكثر."),
    ("Yellow", "sara", "sara", "حلوة، بس بحب Clocks أكثر."),
    ("Bohemian Rhapsody", "omar", "sara", "متفقين! خصوصًا الجزء الأخير."),
    ("نسم علينا الهوى", "omar", "lina", "جرّب تسمع ترجمتها، رح تحبها أكثر."),
]

# Songs the automatic search can't find under their Arabic name.
APPLE_LINKS = {
    "لما بدا يتثنى": "https://music.apple.com/jo/album/lamma-bada-yatathanna/1420452162?i=1420452175",
    "أنت عمري": "https://music.apple.com/jo/song/anta-oumri/1439420809",  # its own record, not a collection
}

FEATURED = "عالبال"
# Waits for a moderator, to try the review flow in the admin.
PENDING = ("Ya Rayah", "Rachid Taha", "روك", "omar")


class Command(BaseCommand):
    help = "Fill the database with demo listeners, songs and ratings."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Run even when DEBUG is off.")

    @transaction.atomic
    def handle(self, *args, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("seed_demo is for development. Set DJANGO_DEBUG=1, or pass --force.")

        users = {}
        for username, (display_name, bio) in LISTENERS.items():
            user, created = get_user_model().objects.get_or_create(username=username)
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            profile, _ = Profile.objects.get_or_create(user=user, defaults={"bio": bio})
            if not profile.display_name:
                profile.display_name = display_name
                profile.save(update_fields=["display_name"])
            users[username] = user

        songs, added = {}, 0
        for title, artist, year, genre, by, story in SONGS:
            song, created = Song.objects.get_or_create(title=title, artist=artist, defaults={
                "year": year, "genre": genre, "description": story,
                "submitted_by": users[by], "featured": title == FEATURED,
            })
            if created:  # songs that were already there keep their review status
                song.approve(reviewer=None)
                added += 1
            songs[title] = song

        for title, link in APPLE_LINKS.items():
            SongPreview.objects.get_or_create(song=songs[title], defaults={"apple_url": link})

        title, artist, genre, by = PENDING
        Song.objects.get_or_create(title=title, artist=artist,
                                   defaults={"genre": genre, "submitted_by": users[by]})

        rated = 0
        for title, username, rating, comment in RATINGS:
            _, created = Review.objects.get_or_create(song=songs[title], user=users[username], rating__isnull=False,
                                                      defaults={"rating": rating, "comment": comment})
            rated += int(created)
            SongReaction.objects.get_or_create(song=songs[title], user=users[username],
                                               defaults={"kind": "like" if rating > 3 else "ok"})

        for title, username, text in COMMENTS:
            Review.objects.get_or_create(song=songs[title], user=users[username], rating=None, comment=text)

        for title, rater, replier, text in REPLIES:
            review = Review.objects.filter(song=songs[title], user=users[rater], rating__isnull=False).first()
            if review:
                ReviewReply.objects.get_or_create(review=review, user=users[replier], text=text)

        self.stdout.write(self.style.SUCCESS(
            f"Added {added} songs and {rated} ratings. "
            f"Log in as {', '.join(LISTENERS)} with the password \"{DEMO_PASSWORD}\"."
        ))
