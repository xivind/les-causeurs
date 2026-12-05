"""Neutral names for new agents, from built-in lists: free, instant and never "Furious Fred"."""

import random
from collections.abc import Collection

FIRST_NAMES = (
    "Ada", "Alma", "Anders", "Anna", "Arne", "Ben", "Bianca", "Carl",
    "Clara", "Dara", "David", "Edith", "Elena", "Emil", "Eva", "Felix",
    "Fred", "Greta", "Hana", "Hugo", "Ida", "Ines", "Ivan", "Jonas",
    "June", "Karin", "Lars", "Lea", "Leon", "Lina", "Luca", "Maja",
    "Marta", "Max", "Mira", "Nils", "Nina", "Noor", "Omar", "Paula",
    "Ravi", "Rosa", "Sally", "Sam", "Sara", "Tom", "Vera", "Yusuf",
)  # fmt: skip

LAST_NAMES = (
    "Abbott", "Alder", "Bauer", "Berg", "Brandt", "Carver", "Castillo", "Dahl",
    "Ellis", "Fischer", "Foster", "Garcia", "Haas", "Holm", "Iversen", "Jansen",
    "Keller", "Kowalski", "Lindqvist", "Lund", "Marsh", "Moreau", "Nakamura", "Novak",
    "Okafor", "Olsen", "Patel", "Perez", "Quinn", "Reyes", "Ruiz", "Sato",
    "Schmidt", "Silva", "Strand", "Tanaka", "Thorne", "Torres", "Varga", "Vogel",
    "Walsh", "Weber", "Wong", "Yilmaz", "Zimmer", "Hartley", "Mendes", "Rowe",
)  # fmt: skip

_ATTEMPTS = 20


def generate_name(rng: random.Random, avoid: Collection[str] = ()) -> str:
    """Return "First Last", trying up to 20 times to find one not in avoid."""
    name = ""
    for _ in range(_ATTEMPTS):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        if name not in avoid:
            break
    return name
