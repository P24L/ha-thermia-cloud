"""Numbers: writable sliders/integers with the cloud's own limits."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ThermiaConfigEntry
from .entity import ThermiaEntity
from .writer import async_write_register

PARALLEL_UPDATES = 1  # writes are serialized


async def async_setup_entry(
    hass: HomeAssistant, entry: ThermiaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        ThermiaNumber(runtime.coordinator, plan, runtime.names[plan.key])
        for runtime in entry.runtime_data.installations
        for plan in runtime.plans
        if plan.platform == "number"
    )


class ThermiaNumber(ThermiaEntity, NumberEntity):
    def __init__(self, coordinator, plan, name) -> None:  # type: ignore[no-untyped-def]
        super().__init__(coordinator, plan, name)
        assert plan.min_value is not None and plan.max_value is not None
        self._attr_native_step = plan.step or 1.0
        self._attr_native_unit_of_measurement = plan.unit
        self._attr_device_class = plan.device_class
        self._attr_mode = NumberMode.SLIDER if plan.number_mode == "slider" else NumberMode.BOX

    @property
    def native_min_value(self) -> float:
        return self._limit("min_value")

    @property
    def native_max_value(self) -> float:
        return self._limit("max_value")

    def _limit(self, name: str) -> float:
        """The limit the cloud reports now; the one seen at discovery while it reports none."""
        data = self.coordinator.data
        live = data.values.get(self.plan.register_id) if data else None
        value = getattr(live, name, None)
        return float(value if value is not None else getattr(self.plan, name))

    @property
    def native_value(self) -> float | None:
        return self._value

    async def async_set_native_value(self, value: float) -> None:
        await async_write_register(self.coordinator, self.plan.register_id, value)
