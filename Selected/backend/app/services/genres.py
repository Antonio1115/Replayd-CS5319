"""Genres shown as Home shelves and Browse tiles.

`itunes_id` is Apple's genre id, used for the per-genre top charts. `matches` are the genre names
iTunes puts on catalog items, used to build a shelf from local data when the charts can't be reached.
`hue` is the tile color (an OKLCH hue) for the Browse page.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Genre:
    slug: str
    name: str
    itunes_id: int
    matches: tuple[str, ...]
    hue: int

    def public(self) -> dict:
        data = asdict(self)
        del data["matches"]
        return data


GENRES = [
    Genre("pop", "Pop", 14, ("Pop", "K-Pop"), 330),
    Genre("hip-hop", "Hip-Hop", 18, ("Hip-Hop/Rap", "Rap", "Hip-Hop"), 25),
    Genre("rnb", "R&B / Soul", 15, ("R&B/Soul", "Soul", "Contemporary R&B", "Motown"), 290),
    Genre("rock", "Rock", 21, ("Rock", "Hard Rock", "Classic Rock"), 15),
    Genre("alternative", "Alternative", 20, ("Alternative", "Indie Rock", "Indie Pop"), 175),
    Genre("country", "Country", 6, ("Country",), 70),
    Genre("dance", "Dance & Electronic", 17, ("Dance", "Electronic", "House"), 250),
    Genre("latin", "Latin", 12, ("Latin", "Urbano latino", "Música Mexicana"), 45),
    Genre("jazz", "Jazz", 11, ("Jazz",), 220),
    Genre("kpop", "K-Pop", 51, ("K-Pop",), 350),
]

GENRES_BY_SLUG = {g.slug: g for g in GENRES}
