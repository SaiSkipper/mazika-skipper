"""Finds the 30-second preview and the cover Apple publishes for a song, with its free search service.

    https://performance-partners.apple.com/search-api

Apple lists Arabic songs under names in Latin letters, so names are also compared by
their consonants: "فيروز" and "Fairouz" are both f-r-z. A song counts as found only when the
title and the artist both match: silence is better than somebody else's song.
"""
import colorsys
import json
import logging
import re
import unicodedata
from datetime import timedelta
from io import BytesIO
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from django.core.cache import cache
from django.utils import timezone
from PIL import Image

from .models import SongPreview

logger = logging.getLogger(__name__)

SEARCH_URL = "https://itunes.apple.com/search"
LOOKUP_URL = "https://itunes.apple.com/lookup"
TIMEOUT = 5  # seconds
LOOK_AGAIN_AFTER = timedelta(days=30)
REST_AFTER_FAILURE = 60  # seconds
LARGEST_THUMBNAIL = 500_000  # bytes
APPLE_HOSTS = ("apple.com", "mzstatic.com")

ARABIC_SOUNDS = {
    "ب": "b", "ت": "t", "ث": "t", "ج": "j", "ح": "h", "خ": "k", "د": "d", "ذ": "d", "ر": "r", "ز": "z", "س": "s",
    "ش": "s", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "غ": "g", "ف": "f", "ق": "k", "ك": "k", "ل": "l", "م": "m",
    "ن": "n", "ه": "h",
}
LATIN_PAIRS = {"sh": "s", "ch": "s", "th": "t", "kh": "k", "gh": "g", "dh": "d", "ph": "f"}
LATIN_SOUNDS = {"q": "k", "c": "k", "g": "j", "p": "b", "v": "f"}
# Versions a listener wouldn't expect to hear, unless the title asks for one.
OTHER_VERSIONS = re.compile(
    r"\b(live|remix|mix|edit|karaoke|instrumental|cover|tribute|acoustic|sped up|slowed|version|duet|retake|rework|bootleg|medley)\b|ريمكس|كاريوكي|موسيقى فقط", re.I)
IN_BRACKETS = re.compile(r"\s*[(\[].*?[)\]]|\s+-\s+.*$")
ARABIC = re.compile(r"[\u0600-\u06ff]")


def _plain(text):
    text = unicodedata.normalize("NFKD", text).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c)).replace("&", " and ")
    return " ".join(re.findall(r"\w+", re.sub(r"['’`ʿʾ]", "", text)))


def _sounds(text):
    """The consonants of a name, the same for its Arabic and its Latin spelling."""
    text = _plain(text)
    for pair, sound in LATIN_PAIRS.items():
        text = text.replace(pair, sound)
    # The feminine ending is read "a" or "t" depending on the word after it, and h is often left out.
    letters = [ARABIC_SOUNDS.get(c) or LATIN_SOUNDS.get(c, c) for c in text if c not in "aeiouywh0123456789 ة"]
    letters = [c for c in letters if c.isascii() and c != "h"]
    return "".join(c for i, c in enumerate(letters) if i == 0 or c != letters[i - 1])


def _same(ours, theirs):
    if _plain(ours) == _plain(theirs):
        return True
    # Only across alphabets: in one alphabet, "Yellow" and "Yell" must stay different songs.
    if bool(ARABIC.search(ours)) == bool(ARABIC.search(theirs)):
        return False
    sounds = _sounds(ours)
    return len(sounds) >= 2 and sounds == _sounds(theirs)


def _same_artist(ours, theirs):
    """Apple may add the band or a guest: "Dave Brubeck" is found in "The Dave Brubeck Quartet"."""
    if _same(ours, theirs):
        return True
    return f" {_plain(ours)} " in f" {_plain(theirs)} "


def _trusted(url):
    """Links from the answer end up on our page, so only Apple's own https addresses are kept."""
    parts = urlsplit(url or "")
    host = parts.hostname or ""
    return parts.scheme == "https" and any(host == name or host.endswith("." + name) for name in APPLE_HOSTS)


def _other_version(title, name):
    return bool(OTHER_VERSIONS.search(name)) and not OTHER_VERSIONS.search(title)


def best_match(title, artist, results):
    found = []
    for order, result in enumerate(results):
        name = result.get("trackName") or ""
        if not (_trusted(result.get("previewUrl")) and _same_artist(artist, result.get("artistName") or "")):
            continue
        exact = _same(title, name)
        if not exact and not _same(title, IN_BRACKETS.sub("", name)):
            continue
        found.append((_other_version(title, name), not exact, order, result))
    return min(found, key=lambda match: match[:3])[3] if found else None


def _ask(url, **params):
    with urlopen(f"{url}?{urlencode(params)}", timeout=TIMEOUT) as answer:  # noqa: S310 (fixed https address)
        return json.load(answer).get("results", [])


def _track_id(apple_url):
    """The song's number in an Apple Music link: .../album/name/123?i=456 or .../song/name/456"""
    parts = urlsplit(apple_url)
    number = parse_qs(parts.query).get("i", [""])[0]
    if not number and "/song/" in parts.path:
        number = parts.path.rstrip("/").rsplit("/", 1)[-1]
    return number if number.isdecimal() else ""


def search(song, apple_url=""):
    """Apple's entry for the song, or None. Raises URLError, OSError or ValueError when Apple can't be reached."""
    track = _track_id(apple_url)
    if track:
        results = _ask(LOOKUP_URL, id=track, country="JO") or _ask(LOOKUP_URL, id=track, country="US")
        return next((r for r in results if _trusted(r.get("previewUrl"))), None)
    # The song itself first; then everything by the artist, which finds songs listed under another spelling.
    # Jordan's store knows Arabic names, the American one has some songs it lacks.
    second_best = None
    for term, limit in ((f"{song.artist} {song.title}", 25), (song.artist, 200)):
        for country in ("JO", "US"):
            match = best_match(song.title, song.artist,
                               _ask(SEARCH_URL, term=term, entity="song", limit=limit, country=country))
            if match and not _other_version(song.title, match["trackName"]):
                return match
            second_best = second_best or match
    return second_best


def tone_of(image):
    """A dark colour in the spirit of a cover, for the page behind it. White text on it is always readable."""
    pixels = image.convert("RGB").resize((40, 40)).tobytes()
    hues = [0.0] * 24
    colourful = 0.0
    for at in range(0, len(pixels), 3):
        hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in pixels[at:at + 3]))
        weight = saturation * value
        hues[int(hue * 24) % 24] += weight
        colourful += weight / 1600
    # A colour is judged with its neighbours, so a red split over two steps still wins over a smaller blue.
    around = [hues[i - 1] / 2 + hues[i] + hues[(i + 1) % 24] / 2 for i in range(24)]
    hue = (around.index(max(around)) + 0.5) / 24
    # Black and white covers get a quiet grey; the rest keep more colour the more colourful they are.
    saturation = min(0.62, 0.22 + colourful * 1.5) if colourful > 0.05 else 0.05
    # Blue looks darker than the others at the same lightness, yellow and green look lighter.
    lightness = 0.19 if 0.55 < hue < 0.8 else 0.135 if 0.1 < hue < 0.5 else 0.165
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in colorsys.hls_to_rgb(hue, lightness, saturation))


def _cover(found):
    """The cover's address at a good size, and its colour. Empty when there is none."""
    small = found.get("artworkUrl100") or ""
    if not _trusted(small):
        return "", ""
    with urlopen(small, timeout=TIMEOUT) as answer:  # noqa: S310 (one of Apple's https addresses)
        data = answer.read(LARGEST_THUMBNAIL)
    return small.replace("/100x100bb", "/1000x1000bb"), tone_of(Image.open(BytesIO(data)))


def preview_for(song):
    """The song's stored preview, looked up the first time someone wants to hear it."""
    preview = SongPreview.objects.filter(song=song).first() or SongPreview(song=song)
    names = f"{song.title}\n{song.artist}"
    fresh = preview.checked_at and preview.names == names
    complete = preview.audio_url and preview.art_url
    if fresh and (complete or timezone.now() - preview.checked_at < LOOK_AGAIN_AFTER):
        return preview
    # Anyone can ask for a preview, so while Apple is not answering, repeated visits must not keep the server waiting for it.
    resting = f"apple-rest-{song.pk}"
    if cache.get(resting):
        return preview
    if preview.checked_at and preview.names != names:
        preview.apple_url = ""  # the title or artist was corrected: the old link may be another song
    try:
        found = search(song, preview.apple_url) or {}
        art, tone = _cover(found)
    except (URLError, OSError, ValueError, Image.DecompressionBombError) as error:
        logger.warning("Apple's search did not answer for song %s: %s", song.pk, error)
        cache.set(resting, True, REST_AFTER_FAILURE)
        return preview  # not stored, so a listener after that tries again
    link = found.get("trackViewUrl") or ""
    SongPreview.objects.update_or_create(song=song, defaults={
        "audio_url": found.get("previewUrl") or "", "art_url": art, "tone": tone, "names": names, "checked_at": timezone.now(),
        "apple_url": link if _trusted(link) else preview.apple_url,
    })
    return SongPreview.objects.get(song=song)
