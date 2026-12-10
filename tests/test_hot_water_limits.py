"""Hot water start / stop: writable numbers whose limits follow what the cloud reports."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.thermia_cloud.const import (
    CONF_INSTALLATIONS,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DOMAIN,
)

from .fakes import INSTALLATION_ID, FakeApi, FakeAuth


def register(register_id: int, index: int, name: str, value: float, low: float, high: float):  # type: ignore[no-untyped-def]
    """Shaped like the live registers seen on an iTec (2026-12-10)."""
    return {
        "registerId": register_id,
        "registerIndex": index,
        "registerName": name,
        "groupName": "REG_GROUP_HOT_WATER",
        "groupId": 23,
        "presentation": "Slider",
        "modifier": 0,
        "unit": "DegreeCelsius",
        "minValue": low,
        "maxValue": high,
        "step": 1.0,
        "isReadOnly": False,
        "isInvisible": False,
        "registerValue": value,
        "stringRegisterValue": None,
        "timeStamp": "2026-12-10T14:00:00",
        "trueText": None,
        "falseText": None,
        "valueNames": [],
    }


START = register(990001, 1053, "REG_SER_HOT_WATER_START", 43.0, 29.0, 55.0)
STOP = register(990002, 1060, "REG_HOT_WATER_STATUS_STOP", 50.0, 44.0, 65.0)


@pytest.fixture
def api() -> FakeApi:
    api = FakeApi()
    api.extra_hot_water = [START, STOP]
    return api


@pytest.fixture(autouse=True)
def fake_client(api: FakeApi):  # type: ignore[no-untyped-def]
    with patch(
        "custom_components.thermia_cloud.async_build_client",
        side_effect=lambda *_: (None, FakeAuth(), api),
    ):
        yield


def entry_for(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="sub-1",
        data={CONF_USERNAME: "u", CONF_PASSWORD: "p", CONF_REFRESH_TOKEN: "r"},
        options={CONF_INSTALLATIONS: [INSTALLATION_ID], CONF_SCAN_INTERVAL: 60},
    )
    entry.add_to_hass(hass)
    return entry


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def number(hass: HomeAssistant, index: int):  # type: ignore[no-untyped-def]
    eid = er.async_get(hass).async_get_entity_id("number", DOMAIN, f"{INSTALLATION_ID}_{index}")
    assert eid
    return eid, hass.states.get(eid)


async def set_value(hass: HomeAssistant, entity_id: str, value: float) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )


async def test_both_are_writable_and_enabled(hass: HomeAssistant, api: FakeApi) -> None:
    await setup(hass, entry_for(hass))
    start, state = number(hass, 1053)
    assert state.state == "43.0"
    assert (state.attributes["min"], state.attributes["max"]) == (29.0, 55.0)
    assert number(hass, 1060)[1].state == "50.0"
    await set_value(hass, start, 44)
    assert api.writes[-1] == (990001, 44)


async def test_limits_follow_the_cloud(hass: HomeAssistant, api: FakeApi) -> None:
    await setup(hass, entry_for(hass))
    api.extra_hot_water = [START, {**STOP, "minValue": 47.0}]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    stop, state = number(hass, 1060)
    assert state.attributes["min"] == 47.0
    with pytest.raises((HomeAssistantError, ServiceValidationError)):
        await set_value(hass, stop, 45)  # was fine at discovery, no longer is
    assert api.writes == []


async def test_the_old_disabled_read_only_sensor_is_removed(hass: HomeAssistant) -> None:
    entry = entry_for(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{INSTALLATION_ID}_1053",
        config_entry=entry,
        disabled_by=er.RegistryEntryDisabler.INTEGRATION,
    )
    await setup(hass, entry)
    assert registry.async_get(old.entity_id) is None
    assert number(hass, 1053)[1] is not None


async def test_installed_with_hot_water_off_they_appear_after_it_is_switched_on(
    hass: HomeAssistant, api: FakeApi
) -> None:
    """No restart and no button: the unknown ids in a polled group trigger a rediscovery."""
    unknown = register(990003, 1999, "REG_SOME_FUTURE_HOT_WATER_SETTING", 1.0, 0.0, 9.0)
    api.extra_hot_water = []  # hot water off: the cloud does not send them
    await setup(hass, entry_for(hass))
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("number", DOMAIN, f"{INSTALLATION_ID}_1053") is None

    api.extra_hot_water = [START, STOP, unknown]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()

    assert number(hass, 1053)[1].state == "43.0"
    assert number(hass, 1060)[1].state == "50.0"
    # a name the catalog does not know is offered too, but disabled
    entity_id = registry.async_get_entity_id("number", DOMAIN, f"{INSTALLATION_ID}_1999")
    assert entity_id
    assert registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_unknown_settings_raise_a_repair_notice(hass: HomeAssistant, api: FakeApi) -> None:
    api.extra_hot_water = [
        START,  # known: not reported
        register(990004, 1998, "REG_SER_SOMETHING_NEW", 1.0, 0.0, 9.0),
    ]
    entry = entry_for(hass)
    await setup(hass, entry)
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"unknown_settings_{entry.entry_id}_{INSTALLATION_ID}"
    )
    assert issue is not None
    assert issue.translation_placeholders == {"registers": "REG_SER_SOMETHING_NEW"}
    assert issue.learn_more_url and "new-model" in issue.learn_more_url


async def test_a_fully_known_pump_gets_no_notice(hass: HomeAssistant) -> None:
    entry = entry_for(hass)
    await setup(hass, entry)
    assert not ir.async_get(hass).async_get_issue(
        DOMAIN, f"unknown_settings_{entry.entry_id}_{INSTALLATION_ID}"
    )
