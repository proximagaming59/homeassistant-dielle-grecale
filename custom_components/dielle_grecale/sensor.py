"""Six verified Dielle Grecale 70 sensors; diagnostic registers are internal only."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTemperature

from .const import DOMAIN, EXHAUST_ID, ROOM_ID, STATE_ID, LEGACY_STATE_SENSOR_ID, STATE_NAMES, TARGET_ID, FLAME_POWER_ID, FAN_POWER_ID, power_option
from .entity import DielleEntity
from .pellet_sensor import pellet_mirrors

# Keep the existing unique IDs for clean upgrades of already-created entities.
SENSOR_NAMES = {
    ROOM_ID: "Température ambiante",
    TARGET_ID: "Consigne de température",
    EXHAUST_ID: "Température des fumées",
    STATE_ID: "État du poêle",
    FLAME_POWER_ID: "Puissance de la flamme",
    FAN_POWER_ID: "Puissance de la ventilation",
}
TEMPS = {EXHAUST_ID, ROOM_ID, TARGET_ID}

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        DielleSensor(coordinator, entry, register)
        for register in SENSOR_NAMES if register in (coordinator.data or {})
    ]
    # Same config entry and device identifiers as the existing stove sensors.
    entities.extend(pellet_mirrors(coordinator, entry))
    async_add_entities(entities)

class DielleSensor(DielleEntity, SensorEntity):
    def __init__(self, coordinator, entry, register):
        super().__init__(coordinator, entry)
        self.register = register
        # Preserve the existing HA sensor identity even though the true state
        # now comes from 2WC/0310, NOT the old 2WL c8183.
        unique_register = LEGACY_STATE_SENSOR_ID if register == STATE_ID else register
        self._attr_unique_id = f"{self._device_id}_register_{unique_register}"
        self._attr_name = SENSOR_NAMES[register]
        self._attr_icon = (
            "mdi:fireplace" if register == STATE_ID else
            "mdi:fire" if register == FLAME_POWER_ID else
            "mdi:fan" if register == FAN_POWER_ID else None
        )
        if register in TEMPS:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self):
        return super().available and self.register in (self.coordinator.data or {})

    @property
    def native_value(self):
        reading = (self.coordinator.data or {}).get(self.register)
        if reading is None:
            return None
        if self.register == STATE_ID:
            return STATE_NAMES.get(reading.value, f"État inconnu ({reading.value})")
        if self.register in (FLAME_POWER_ID, FAN_POWER_ID):
            return power_option(reading.value)
        return reading.value
