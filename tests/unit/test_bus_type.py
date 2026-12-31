"""Tests for choosing the type of a bus."""

import pytest

from custom_components.mtc_live_tracker.bus_type import BusType, find_bus_type


@pytest.mark.parametrize(
    ("service", "electric", "ac", "low_floor", "expected"),
    [
        ("", False, False, False, BusType.ORDINARY),
        ("", False, False, True, BusType.LOW_FLOOR),
        ("", False, False, None, None),
        ("Deluxe", False, False, None, BusType.DELUXE),
        ("Deluxe", True, False, True, BusType.ELECTRIC),
        ("", True, True, True, BusType.ELECTRIC_AC),
        ("Deluxe, Premium", True, False, True, BusType.PREMIUM),
        ("Express", False, False, False, BusType.EXPRESS),
        ("Express, Small bus", False, False, False, BusType.SMALL),
        ("Ladies only", False, False, False, BusType.LADIES),
    ],
)
def test_the_most_telling_type_wins(
    service: str,
    electric: bool,
    ac: bool,
    low_floor: bool | None,
    expected: BusType | None,
) -> None:
    """These are the combinations Reclaim sends."""
    found = find_bus_type(service, electric=electric, ac=ac, low_floor=low_floor)
    assert found is expected
