"""Shared setup for tests inside Home Assistant."""

from collections.abc import Iterator
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.mtc_live_tracker.const import DOMAIN
from tests.fakes import BROADWAY, NOW, FakeReclaim


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let the test Home Assistant load this integration."""


@pytest.fixture(autouse=True)
def _fixed_time(freezer: FrozenDateTimeFactory) -> None:
    """Start every test at the time the made-up replies were sent."""
    freezer.move_to(NOW)


@pytest.fixture
def reclaim() -> Iterator[FakeReclaim]:
    """Replace the web session, so no test reaches Reclaim."""
    fake = FakeReclaim()
    with patch(
        "custom_components.mtc_live_tracker.coordinator.async_get_clientsession",
        return_value=fake,
    ):
        yield fake


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a saved Broadway stop."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=BROADWAY.name,
        data={
            "name": BROADWAY.name,
            "all_stop_ids": list(BROADWAY.stop_ids),
            "latitude": BROADWAY.latitude,
            "longitude": BROADWAY.longitude,
        },
        options={
            "routes": [],
            "destinations": [],
            "stop_ids": list(BROADWAY.stop_ids),
            "scan_interval": 60,
        },
    )
    entry.add_to_hass(hass)
    return entry
