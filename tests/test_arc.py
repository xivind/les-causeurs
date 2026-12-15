"""The arc's settings: how the salon is measured, the same in every mode."""

from causeurs.rules.arc import ArcSettings


def test_the_arc_settings() -> None:
    assert ArcSettings() == ArcSettings(
        6, 0.5, 0.4, 0.75, 6, 0.8, 0.1, 0.3, 0.5, 0.8, 2, 0.4, 0.5, 4
    )
