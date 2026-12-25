# Mazika Skipper | مازيكا سكيبر

[![tests](https://github.com/SaiSkipper/mazika-skipper/actions/workflows/tests.yml/badge.svg)](https://github.com/SaiSkipper/mazika-skipper/actions/workflows/tests.yml)
![Django](https://img.shields.io/badge/Django-5-092E20?logo=django&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

A bilingual (Arabic / English) Django site where listeners share songs they love together with the story behind them. Every submission waits for a moderator before it goes public; approved songs can be browsed by genre, searched, and rated.

![Home page](docs/screenshots/home.png)

## Features

- **Records in 3D**: the home page is a line of real records from the site, standing on a polished floor. Skip, drag or tap to move through them. A song's page puts its sleeve in your hands: turn it over to read the story on the back.
- **Songs you can hear**: skipping plays 30 seconds of the song that comes to the front while the line behind it moves to the music. One button turns the sound off, and the choice is remembered. Previews come from Apple's free search service; a song is played only when both its title and artist match, in Arabic or Latin spelling, and an admin can paste the right Apple Music link on the song's admin page.
- **The cover sets the colour**: each song shows its record's real cover, and the whole page takes a dark colour from it that keeps white text readable. A song without a cover gets one set in type, and the submit page prints the sleeve live as the form is filled in.
- **Song submissions with moderation**: members submit a song with its artist, year, genre, cover image and story. It stays private until a moderator publishes it from the admin dashboard's review queue. Members can follow the status of their requests on their profile.
- **Browse, search and filter**: genre tabs with song counts, search by title, artist or genre, and paged results.
- **Ratings, reviews and replies**: one rating per listener per song (1 to 5 with an optional comment), which they can update later, and listeners can reply to each other's ratings. Each song shows its average rating, and the home page charts the best-rated songs, with moderator picks first.
- **Quick reactions**: like, it's ok, meh or dislike, one per listener per song, changed or taken back with a tap from the home page or the song's page. They stay apart from the star average.
- **Profiles**: a display name, photo, bio and social links, the songs a member shared, and their recent ratings. Members can change their username to any name nobody else has (letter case ignored).
- **Arabic and English**: a full right-to-left and left-to-right layout, switchable from any page, with mixed-direction text handled correctly.
- **Accessible, responsive design**: keyboard focus styles, a skip link, reduced-motion support, and layouts from phone to desktop. Every page works as plain HTML when WebGL or JavaScript is unavailable.

![Song page](docs/screenshots/song.png)

## Security

- Settings come from environment variables. Debug mode is off unless enabled, and production refuses to start without a secret key.
- Login is locked for an hour after 5 failed attempts for the same account and IP ([django-axes](https://github.com/jazzband/django-axes)). The client IP is read safely behind a configurable number of proxies.
- Uploads are stored under random names, limited in file size and pixel count (this blocks decompression bombs), and oversized requests are rejected before they are read.
- HTTPS-only cookies, HSTS, `X-Frame-Options: DENY`, no MIME sniffing and a strict referrer policy in production.

## Tech stack

Python · Django 5.2 · SQLite · Pillow · django-axes · HTML · CSS · vanilla JavaScript · [three.js](https://threejs.org) (bundled in `static/music/vendor`, no build step)

## Running it locally

In PowerShell on Windows:

```powershell
git clone https://github.com/SaiSkipper/mazika-skipper.git
cd mazika-skipper
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:DJANGO_DEBUG = "1"
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py createsuperuser
.venv\Scripts\python manage.py seed_demo      # optional: demo listeners, songs and ratings
.venv\Scripts\python manage.py find_covers    # optional: fetch every song's cover now, not on its first visit
.venv\Scripts\python manage.py runserver
```

On macOS and Linux, write `.venv/bin/python` instead of `.venv\Scripts\python`, and `export DJANGO_DEBUG=1`.

Then open http://127.0.0.1:8000. Approve submitted songs from http://127.0.0.1:8000/admin.

`seed_demo` adds 14 songs, ratings, replies and three listeners with display names (`lina`, `omar`, `sara`, password `listen-to-the-story`), plus one song waiting for review so you can try approving it in the admin. It only runs with `DJANGO_DEBUG=1` and adds only what is missing.

Run the tests with `.venv\Scripts\python manage.py test music`. Set `DJANGO_SECRET_KEY` to any value, or `DJANGO_DEBUG=1`.

## Deployment settings

| Variable | Purpose |
| --- | --- |
| `DJANGO_DEBUG=1` | Local development only. Without it the site runs in production mode. |
| `DJANGO_SECRET_KEY` | Required in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names, e.g. `example.com,www.example.com`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://example.com`. |
| `DJANGO_BEHIND_HTTPS_PROXY=1` | When HTTPS ends at a proxy (nginx or a hosting platform). |
| `DJANGO_PROXY_COUNT` | Number of proxies in front of Django, so the visitor's real IP is used. |

In production, serve `media/` and `staticfiles/` (`python manage.py collectstatic`) from the web server, and set the same 10 MB request limit there too (`client_max_body_size 10m;` in nginx). To unlock a locked-out login: `python manage.py axes_reset`.

---

## بالعربي

مازيكا سكيبر موقع لمشاركة الأغاني مع حكايات الناس عنها. العضو بيرسل الأغنية مع اسم الفنان والنوع والصورة وكلامه عنها، وما بتظهر للناس إلا بعد ما يوافق عليها مشرف.

**طريقة العمل:**

1. المستمع بينشئ حساب وبيختار **شارك أغنية** من فوق الصفحة.
2. بيكتب اسم الأغنية والفنان والسنة والنوع، وبيرفع صورة وبيحكي حكايته معها.
3. الطلب بيضل بانتظار الموافقة، والعضو بيشوف حالته بملفه الشخصي.
4. المشرف بيراجع الطلب من لوحة الإدارة وبيوافق عليه أو بيرفضه.
5. الأغاني المقبولة بتظهر بالصفحة الرئيسية، وبتقدر تفلترها حسب النوع أو تبحث عنها.
6. المستمعين بيقيّموا الأغاني وبيكتبوا آراءهم، وكل واحد بيقدر يعدّل تقييمه.

**سماع الأغاني:** كل ما تعمل سكيب بالصفحة الرئيسية بتشتغل 30 ثانية من الأغنية، وزر واحد بيطفي الصوت. المقاطع بتيجي من Apple. إذا أغنية ما إلها مقطع أو طلع غلط، حط رابطها على Apple Music بصفحة الأغنية بلوحة الإدارة.

**إعطاء صلاحية المراجعة لشخص ثاني:** من لوحة الإدارة، فعّل للمستخدم **Staff status** واعطيه صلاحيتي **Music → song → Can view song** و **Can change song**. بتقدر تحط الصلاحيات بمجموعة اسمها مثلًا "Song Moderators". ما تعطيه **Superuser status** إلا إذا احتاج كل الصلاحيات.

## الرخصة

MIT، شوف ملف [LICENSE](LICENSE).
