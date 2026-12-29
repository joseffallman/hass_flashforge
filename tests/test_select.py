"""Tests for the Flashforge select entity."""

from unittest.mock import MagicMock

from custom_components.flashforge.select import FlashForgeSelect


def test_default_options_are_not_shared() -> None:
    """Each select has its own default options list."""
    coordinator = MagicMock()
    first = FlashForgeSelect(coordinator)
    second = FlashForgeSelect(coordinator)

    first.options.append("first.gx")

    assert second.options == []
