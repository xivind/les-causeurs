"""The name generator."""

import random

from causeurs.names import FIRST_NAMES, LAST_NAMES, generate_name


def test_lists_are_long_and_free_of_duplicates() -> None:
    assert len(FIRST_NAMES) == 48
    assert len(LAST_NAMES) == 48
    assert len(set(FIRST_NAMES)) == len(FIRST_NAMES)
    assert len(set(LAST_NAMES)) == len(LAST_NAMES)


def test_a_name_is_a_first_and_a_last_name() -> None:
    first, last = generate_name(random.Random(1)).split(" ")

    assert first in FIRST_NAMES
    assert last in LAST_NAMES


def test_the_same_seed_gives_the_same_name() -> None:
    assert generate_name(random.Random(7)) == generate_name(random.Random(7))


def test_avoids_names_already_taken() -> None:
    taken = generate_name(random.Random(3))

    assert generate_name(random.Random(3), avoid={taken}) != taken


def test_gives_up_avoiding_after_twenty_tries() -> None:
    every_name = {f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES}

    assert generate_name(random.Random(3), avoid=every_name) in every_name
