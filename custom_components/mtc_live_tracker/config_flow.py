"""Screens for adding a stop and changing its settings."""

from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)

from .const import (
    CONF_ALL_STOP_IDS,
    CONF_DESTINATIONS,
    CONF_ROUTES,
    CONF_STOP_IDS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .coordinator import get_client
from .reclaim import ReclaimError, Stop

CONF_STOP = "stop"


class MtcConfigFlow(ConfigFlow, domain=DOMAIN):
    """Search for a stop by name, pick a match, then choose its settings."""

    def __init__(self) -> None:
        """Start without any search results."""
        self._stops: list[Stop] = []
        self._stop: Stop
        self._routes: list[str] = []
        self._destinations: list[str] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MtcOptionsFlow:
        """Let the user change the settings later."""
        return MtcOptionsFlow()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user switch to another stop and keep the same entities."""
        return await self.async_step_user()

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
        """Ask which of the matching stops to use."""
        if user_input is not None:
            self._stop = self._stops[int(user_input[CONF_STOP])]
            self._routes = await _routes_at(self.hass, self._stop)
            self._destinations = await _destinations_from(self.hass, self._stop)
            return await self.async_step_settings()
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

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the optional settings, then save the stop."""
        stop = self._stop
        if user_input is None:
            return self.async_show_form(
                step_id="settings",
                data_schema=self.add_suggested_values_to_schema(
                    _settings_schema(stop.stop_ids, self._routes, self._destinations),
                    {
                        CONF_STOP_IDS: list(stop.stop_ids),
                        CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                    },
                ),
            )
        options = _clean_settings(user_input, stop.stop_ids)
        data = {
            CONF_NAME: stop.name,
            CONF_ALL_STOP_IDS: list(stop.stop_ids),
            CONF_LATITUDE: stop.latitude,
            CONF_LONGITUDE: stop.longitude,
        }
        title = _title(stop.name, options)
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), title=title, data=data, options=options
            )
        self._async_abort_entries_match(
            {
                **data,
                CONF_STOP_IDS: options[CONF_STOP_IDS],
                CONF_ROUTES: options[CONF_ROUTES],
                CONF_DESTINATIONS: options[CONF_DESTINATIONS],
            }
        )
        return self.async_create_entry(title=title, data=data, options=options)


class MtcOptionsFlow(OptionsFlowWithReload):
    """Change the settings of a stop."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the current settings and save the new ones."""
        data = self.config_entry.data
        stop = Stop(
            name=data[CONF_NAME],
            stop_ids=tuple(data[CONF_ALL_STOP_IDS]),
            latitude=data[CONF_LATITUDE],
            longitude=data[CONF_LONGITUDE],
        )
        if user_input is not None:
            options = _clean_settings(user_input, stop.stop_ids)
            entry = self.config_entry
            # Leave a name alone if the user chose it.
            if entry.title == _title(stop.name, entry.options):
                self.hass.config_entries.async_update_entry(
                    entry, title=_title(stop.name, options)
                )
            return self.async_create_entry(data=options)
        # Keep earlier choices on the form even if Reclaim no longer lists them.
        chosen = self.config_entry.options.get(CONF_DESTINATIONS, [])
        destinations = await _destinations_from(self.hass, stop)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _settings_schema(
                    stop.stop_ids,
                    await _routes_at(self.hass, stop),
                    sorted({*destinations, *chosen}),
                ),
                self.config_entry.options,
            ),
        )


async def _routes_at(hass: HomeAssistant, stop: Stop) -> list[str]:
    """Return the routes to suggest; the user can also type others."""
    try:
        departures = await get_client(hass).departures(stop)
    except ReclaimError:
        return []
    live = {bus.route for bus in departures.live}
    return sorted(live | {item.route for item in departures.scheduled})


async def _destinations_from(hass: HomeAssistant, stop: Stop) -> list[str]:
    """Return the destinations to choose from."""
    try:
        return await get_client(hass).destinations_from(stop)
    except ReclaimError:
        return []


def _settings_schema(
    stop_ids: tuple[str, ...], routes: list[str], destinations: list[str]
) -> probatio.Schema:
    """Return the settings form."""
    return probatio.Schema(
        {
            probatio.Optional(CONF_ROUTES): SelectSelector(
                SelectSelectorConfig(options=routes, multiple=True, custom_value=True)
            ),
            probatio.Optional(CONF_DESTINATIONS): SelectSelector(
                SelectSelectorConfig(options=destinations, multiple=True)
            ),
            probatio.Optional(CONF_STOP_IDS): SelectSelector(
                SelectSelectorConfig(options=list(stop_ids), multiple=True)
            ),
            probatio.Required(CONF_SCAN_INTERVAL): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=MAX_SCAN_INTERVAL,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement=UnitOfTime.SECONDS,
                )
            ),
        }
    )


def _title(stop_name: str, options: Mapping[str, Any]) -> str:
    """Name a stop after its settings, such as "Broadway 42 to Guindy"."""
    title = " ".join([stop_name, *options[CONF_ROUTES]])
    if destinations := options.get(CONF_DESTINATIONS):
        title += f" to {', '.join(destinations)}"
    return title


def _clean_settings(
    answers: dict[str, Any], stop_ids: tuple[str, ...]
) -> dict[str, Any]:
    """Tidy the answers. Choosing no stop IDs means all of them."""
    routes = {route.strip().upper() for route in answers.get(CONF_ROUTES, [])}
    chosen = answers.get(CONF_STOP_IDS) or stop_ids
    return {
        CONF_ROUTES: sorted(routes - {""}),
        CONF_DESTINATIONS: sorted(answers.get(CONF_DESTINATIONS, [])),
        CONF_STOP_IDS: [stop_id for stop_id in stop_ids if stop_id in chosen],
        CONF_SCAN_INTERVAL: int(answers[CONF_SCAN_INTERVAL]),
    }
