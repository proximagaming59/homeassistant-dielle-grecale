"""Explicitly opt-in setpoint control, independent of on/off controls."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.entity import EntityCategory

from .const import (
    DOMAIN, TARGET_ID,
)
from .entity import DielleEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = []
    if coordinator.allow_setpoint:
        entities.append(DielleSetpoint(coordinator, entry))
    entities.append(DiellePelletPriceNumber(coordinator, entry))
    async_add_entities(entities)


class DielleSetpoint(DielleEntity, NumberEntity):
    _attr_name = "Commande de consigne (test local)"
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 10
    _attr_native_max_value = 40
    _attr_native_step = 1
    # Avoid browser input such as 10 -> 100 while typing in a number box.
    # The bounded slider only allows temperatures in [10..40] °C.
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:thermometer-chevron-up"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{self._device_id}_target_control"

    @property
    def native_value(self):
        reading = (self.coordinator.data or {}).get(TARGET_ID)
        return reading.value if reading is not None else None

    @property
    def native_min_value(self):
        reading = (self.coordinator.data or {}).get(TARGET_ID)
        return reading.lower_bound if reading and reading.lower_bound is not None else 10

    @property
    def native_max_value(self):
        reading = (self.coordinator.data or {}).get(TARGET_ID)
        return reading.upper_bound if reading and reading.upper_bound is not None else 40

    @property
    def available(self):
        return super().available and TARGET_ID in (self.coordinator.data or {})

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.set_target(value)




class DiellePelletPriceNumber(DielleEntity, NumberEntity):
    """Editable price on the device page, backed by a persistent HA helper."""

    _attr_name = "Prix du sac de 15 kg"
    _attr_icon = "mdi:currency-eur"
    _attr_native_unit_of_measurement = "€"
    _attr_native_min_value = 0
    _attr_native_max_value = 30
    _attr_native_step = 0.01
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{self._device_id}_pellet_price_view"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_state_change_event(
            self.hass, ["input_number.dielle_prix_sac_granules"],
            self._helper_changed,
        ))

    @callback
    def _helper_changed(self, event):
        self.async_write_ha_state()

    @property
    def available(self):
        return self._source_price() is not None

    def _source_price(self):
        source = self.hass.states.get("input_number.dielle_prix_sac_granules")
        if source is None or source.state in ("unknown", "unavailable"):
            return None
        try:
            return float(source.state)
        except ValueError:
            return None

    @property
    def native_value(self):
        return self._source_price()

    async def async_set_native_value(self, value):
        await self.hass.services.async_call(
            "input_number", "set_value",
            {"entity_id": "input_number.dielle_prix_sac_granules", "value": value},
            blocking=True,
        )
