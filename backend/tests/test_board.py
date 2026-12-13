import pytest

from double_agent.engine.board import ALL_CLUES, Clue, District, Safehouse

HOUSE = Safehouse(
    name="Amber",
    district=District.NORTH,
    floors=5,
    near_river=True,
    roof_access=False,
    basement=True,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("floors>3", "floors>3"),
        ("Floors > 3", "floors>3"),
        ("district = north", "district=North"),
        ("district!=East", "district!=East"),
        ("near river = true", "near_river=yes"),
        ("roof_access=NO", "roof_access=no"),
    ],
)
def test_parse_is_forgiving(text: str, expected: str) -> None:
    assert Clue.parse(text).id == expected


@pytest.mark.parametrize(
    "text", ["floors>8", "floors<1", "district=Up", "color=red", "floors=3", ""]
)
def test_parse_rejects_nonsense(text: str) -> None:
    with pytest.raises(ValueError):
        Clue.parse(text)


@pytest.mark.parametrize(
    ("clue", "fits"),
    [
        ("district=North", True),
        ("district!=North", False),
        ("floors>4", True),
        ("floors>5", False),
        ("floors<6", True),
        ("near_river=yes", True),
        ("roof_access=yes", False),
        ("basement=no", False),
    ],
)
def test_matches(clue: str, fits: bool) -> None:
    assert Clue.parse(clue).matches(HOUSE) is fits


def test_catalogue_round_trips_and_reads_well() -> None:
    assert len(ALL_CLUES) == 28
    for clue in ALL_CLUES:
        assert Clue.parse(clue.id) == clue
        assert clue.describe()
