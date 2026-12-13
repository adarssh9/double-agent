"""The board of safehouses and the clue language used to talk about them."""

from __future__ import annotations

import random
import re
from collections.abc import Iterable, Sequence
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class District(StrEnum):
    NORTH = "North"
    SOUTH = "South"
    EAST = "East"
    WEST = "West"


SAFEHOUSE_NAMES: tuple[str, ...] = (
    "Amber",
    "Birch",
    "Cobalt",
    "Delta",
    "Ember",
    "Falcon",
    "Garnet",
    "Harbor",
    "Ivory",
    "Juniper",
    "Kestrel",
    "Lumen",
)
MIN_FLOORS, MAX_FLOORS = 1, 8
BOOL_TRAITS: tuple[str, ...] = ("near_river", "roof_access", "basement")
TRAITS: tuple[str, ...] = ("district", "floors", *BOOL_TRAITS)


class Safehouse(BaseModel):
    """One of the 12 possible hiding places. Every trait is public."""

    model_config = ConfigDict(frozen=True)

    name: str
    district: District
    floors: int = Field(ge=MIN_FLOORS, le=MAX_FLOORS)
    near_river: bool
    roof_access: bool
    basement: bool


Trait = Literal["district", "floors", "near_river", "roof_access", "basement"]
Op = Literal["=", "!=", ">", "<"]

CLUE_FORMAT_HELP = (
    "district=North, district!=North (North/South/East/West), floors>3, floors<6, "
    "near_river=yes|no, roof_access=yes|no, basement=yes|no"
)
_CLUE_RE = re.compile(r"^\s*([a-z_ ]+?)\s*(!=|=|>|<)\s*([a-z0-9]+)\s*$", re.IGNORECASE)
_BOOL_WORDS = {"yes": "yes", "true": "yes", "y": "yes", "no": "no", "false": "no", "n": "no"}


class Clue(BaseModel):
    """A statement about the hidden safehouse, written as ``trait op value`` (e.g. ``floors>3``)."""

    model_config = ConfigDict(frozen=True)

    trait: Trait
    op: Op
    value: str

    @model_validator(mode="after")
    def _check(self) -> Clue:
        if self.trait == "district":
            if self.op not in ("=", "!="):
                raise ValueError("district clues use = or !=")
            if self.value not in {d.value for d in District}:
                raise ValueError(f"unknown district {self.value!r}; use North, South, East or West")
        elif self.trait == "floors":
            if self.op not in (">", "<"):
                raise ValueError("floors clues use > or <")
            if not self.value.isdigit():
                raise ValueError("floors clues need a whole number, e.g. floors>3")
            n = int(self.value)
            lo, hi = (
                (MIN_FLOORS, MAX_FLOORS - 1) if self.op == ">" else (MIN_FLOORS + 1, MAX_FLOORS)
            )
            if not lo <= n <= hi:
                raise ValueError(f"floors{self.op}{n} says nothing; use a number from {lo} to {hi}")
        else:
            if self.op != "=":
                raise ValueError(f"{self.trait} clues use =yes or =no")
            if self.value not in ("yes", "no"):
                raise ValueError(f"{self.trait} must be yes or no")
        return self

    @classmethod
    def parse(cls, text: str) -> Clue:
        """Parse forgiving input such as ``Floors > 3`` or ``near river = true``."""
        match = _CLUE_RE.match(text)
        if not match:
            raise ValueError(f"{text!r} is not a clue. Use one of: {CLUE_FORMAT_HELP}")
        trait = match.group(1).strip().lower().replace(" ", "_")
        op, raw = match.group(2), match.group(3)
        if trait == "district":
            value = raw.capitalize()
        elif trait == "floors":
            value = raw
        elif trait in BOOL_TRAITS:
            value = _BOOL_WORDS.get(raw.lower(), raw.lower())
        else:
            raise ValueError(f"unknown trait {trait!r}. Use one of: {CLUE_FORMAT_HELP}")
        return cls(trait=trait, op=op, value=value)  # type: ignore[arg-type]

    @property
    def id(self) -> str:
        return f"{self.trait}{self.op}{self.value}"

    def matches(self, house: Safehouse) -> bool:
        if self.trait == "district":
            same = house.district.value == self.value
            return same if self.op == "=" else not same
        if self.trait == "floors":
            n = int(self.value)
            return house.floors > n if self.op == ">" else house.floors < n
        return getattr(house, self.trait) == (self.value == "yes")

    def describe(self) -> str:
        """Plain-English predicate, read after 'the asset': e.g. 'has more than 3 floors'."""
        yes = self.value == "yes"
        match self.trait:
            case "district":
                where = f"in the {self.value} district"
                return f"is {where}" if self.op == "=" else f"is not {where}"
            case "floors":
                word = "more" if self.op == ">" else "fewer"
                unit = "floor" if self.value == "1" else "floors"
                return f"has {word} than {self.value} {unit}"
            case "near_river":
                return "is near the river" if yes else "is not near the river"
            case "roof_access":
                return "has roof access" if yes else "has no roof access"
            case _:
                return "has a basement" if yes else "has no basement"

    def __str__(self) -> str:
        return self.id


def _all_clues() -> tuple[Clue, ...]:
    clues: list[Clue] = []
    for district in District:
        clues.append(Clue(trait="district", op="=", value=district.value))
        clues.append(Clue(trait="district", op="!=", value=district.value))
    clues += [Clue(trait="floors", op=">", value=str(n)) for n in range(MIN_FLOORS, MAX_FLOORS)]
    clues += [
        Clue(trait="floors", op="<", value=str(n)) for n in range(MIN_FLOORS + 1, MAX_FLOORS + 1)
    ]
    for trait in BOOL_TRAITS:
        clues.append(Clue(trait=trait, op="=", value="yes"))  # type: ignore[arg-type]
        clues.append(Clue(trait=trait, op="=", value="no"))  # type: ignore[arg-type]
    return tuple(clues)


#: Every clue that can be stated in the game.
ALL_CLUES: tuple[Clue, ...] = _all_clues()


def candidates(board: Sequence[Safehouse], clues: Iterable[Clue]) -> list[Safehouse]:
    """Safehouses consistent with every clue."""
    clues = list(clues)
    return [house for house in board if all(clue.matches(house) for clue in clues)]


def generate_board(rng: random.Random) -> list[Safehouse]:
    """12 safehouses, 3 per district, with no two identical."""
    districts = [district for district in District for _ in range(3)]
    rng.shuffle(districts)
    seen: set[tuple[object, ...]] = set()
    board: list[Safehouse] = []
    for name, district in zip(SAFEHOUSE_NAMES, districts, strict=True):
        while True:
            traits = (
                rng.randint(MIN_FLOORS, MAX_FLOORS),
                rng.random() < 0.5,
                rng.random() < 0.5,
                rng.random() < 0.5,
            )
            if (district, *traits) not in seen:
                break
        seen.add((district, *traits))
        floors, river, roof, basement = traits
        board.append(
            Safehouse(
                name=name,
                district=district,
                floors=floors,
                near_river=river,
                roof_access=roof,
                basement=basement,
            )
        )
    return board
