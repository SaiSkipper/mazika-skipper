"""The colours of each genre, for songs whose record has no cover to show: a sleeve set
in type alone, and the colour of the page while the song is on it. A song with a real
cover takes its page colour from that instead (previews.tone_of).
"""
from typing import NamedTuple


class GenreLook(NamedTuple):
    ground: str
    ink: str  # text on the ground colour, at least 4.5:1
    room: str  # the page; dark enough for white text


GENRE_LOOKS = {
    "طرب عربي": GenreLook("#7d2a1c", "#f8dcc6", "#3a1712"),
    "روك عربي": GenreLook("#253764", "#dfe7fb", "#1a2442"),
    "إندي عربي": GenreLook("#6e2342", "#fbd3dd", "#3a1626"),
    "بوب": GenreLook("#c98a2e", "#2a1503", "#40280f"),
    "هيب هوب": GenreLook("#98431d", "#ffe7d6", "#3f2011"),
    "روك": GenreLook("#2a2f35", "#eceff2", "#1f2327"),
    "إندي بوب": GenreLook("#8db1c2", "#0e2637", "#1a343f"),
    "جاز": GenreLook("#1d4869", "#dcebf6", "#142f45"),
    "كلاسيكي": GenreLook("#d8c79f", "#2c2412", "#322b1a"),
    "إلكتروني": GenreLook("#3f2768", "#e6dafb", "#261840"),
    "متنوع": GenreLook("#5c2432", "#f7e1e2", "#321520"),
}


def look_of(genre):
    return GENRE_LOOKS.get(genre, GENRE_LOOKS["متنوع"])
