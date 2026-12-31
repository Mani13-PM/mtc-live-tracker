"""Runs the integration in a real Home Assistant with live Reclaim data.

This does not use the Home Assistant test kit, so it works on any version.
"""

import asyncio
import shutil
from pathlib import Path

from homeassistant.bootstrap import async_setup_hass
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.template import Template
from homeassistant.runner import RuntimeConfig
from homeassistant.util import yaml as yaml_util

from custom_components.mtc_live_tracker.const import DOMAIN

BLUEPRINT = Path("blueprints/automation/mtc_live_tracker/bus_is_close.yaml")
CARD = Path("dashboards/next_buses.yaml").read_text(encoding="utf-8")


async def test_add_a_stop_and_an_alert(tmp_path: Path) -> None:
    """A user can add Velachery, and use the dashboard card and the alert."""
    (tmp_path / "configuration.yaml").write_text("automation: !include alerts.yaml\n")
    alerts = tmp_path / "alerts.yaml"
    alerts.write_text("[]\n")
    installed = tmp_path / BLUEPRINT
    installed.parent.mkdir(parents=True)
    shutil.copy(BLUEPRINT, installed)
    hass = await async_setup_hass(RuntimeConfig(config_dir=str(tmp_path)))
    assert hass is not None
    assert not hass.config.recovery_mode
    try:
        await hass.async_start()
        flows = hass.config_entries.flow
        form = await flows.async_init(DOMAIN, context={"source": SOURCE_USER})
        for answers in (
            {"name": "Velachery"},
            {"stop": "0"},
            {"destinations": ["Thiruvanmiyur"], "scan_interval": 60},
        ):
            assert form["type"] is FlowResultType.FORM, form
            form = await flows.async_configure(form["flow_id"], answers)
        assert form["type"] is FlowResultType.CREATE_ENTRY, form
        await asyncio.sleep(5)

        entry = form["result"]
        assert entry.state is ConfigEntryState.LOADED
        live = hass.states.get("binary_sensor.velachery_to_thiruvanmiyur_live_data")
        assert live is not None
        assert live.state == "on"
        etas = hass.states.async_all("sensor")
        assert len([eta for eta in etas if "next_bus" in eta.entity_id]) == 3

        card = yaml_util.parse_yaml(CARD)
        assert isinstance(card, dict)
        text = Template(card["cards"][1]["content"], hass).async_render()
        assert "**Velachery to Thiruvanmiyur**" in text

        (device,) = dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        alerts.write_text(
            "- alias: Bus is close\n"
            "  use_blueprint:\n"
            f"    path: mtc_live_tracker/{BLUEPRINT.name}\n"
            f"    input: {{stop: {device.id}, minutes: 60}}\n"
        )
        await hass.services.async_call("automation", "reload", blocking=True)
        alert = hass.states.get("automation.bus_is_close")
        assert alert is not None
        assert alert.state == "on"
    finally:
        await hass.async_stop(force=True)
