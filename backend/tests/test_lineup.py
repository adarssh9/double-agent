import pytest

from double_agent.lineup import parse_models


def test_default_lineup_is_split_and_cycled() -> None:
    assert parse_models(None, "a, b,c") == ["a", "b", "c", "a", "b", "c"]


def test_cli_models_win_over_the_default() -> None:
    assert parse_models("x,bot", "a,b,c") == ["x", "bot", "x", "bot", "x", "bot"]


def test_empty_lineup_is_an_error() -> None:
    with pytest.raises(ValueError):
        parse_models("", " , ")
