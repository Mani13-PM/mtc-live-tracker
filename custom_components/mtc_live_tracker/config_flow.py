"""Setup screens for adding a stop."""

from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)

from .const import CONF_STOP_IDS, DOMAIN
from .coordinator import get_client
from .reclaim import ReclaimError, Stop

CONF_STOP = "stop"


class MtcConfigFlow(ConfigFlow, domain=DOMAIN):
    """Search for a stop by name, then pick a match."""

    def __init__(self) -> None:
        """Start without any search results."""
        self._stops: list[Stop] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a stop name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._stops = await get_client(self.hass).search_stops(
                    user_input[CONF_NAME]
                )
            except ReclaimError:
                errors["base"] = "cannot_connect"
            else:
                if self._stops:
                    return await self.async_step_stop()
                errors["base"] = "no_stops"
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema({probatio.Required(CONF_NAME): str}), user_input
            ),
            errors=errors,
        )

    async def async_step_stop(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask which of the matching stops to add."""
        if user_input is not None:
            stop = self._stops[int(user_input[CONF_STOP])]
            await self.async_set_unique_id("-".join(sorted(stop.stop_ids)))
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=stop.name,
                data={
                    CONF_NAME: stop.name,
                    CONF_STOP_IDS: list(stop.stop_ids),
                    CONF_LATITUDE: stop.latitude,
                    CONF_LONGITUDE: stop.longitude,
                },
            )
        options = [
            SelectOptionDict(
                value=str(index), label=f"{stop.name} ({', '.join(stop.stop_ids)})"
            )
            for index, stop in enumerate(self._stops)
        ]
        return self.async_show_form(
            step_id="stop",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_STOP): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
        )
