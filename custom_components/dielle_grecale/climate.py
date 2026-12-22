"""Native thermostat, using 2WL read + 2WC experimental commands.

Thermostat readings are always available. 2WC writes require new opt-in.
Fan writing is inferred from 0e/023f metadata and is UNVALIDATED on Grecale 70.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .const import (
    DOMAIN,
    FAN_POWER_ID,
    FLAME_POWER_ID,
    MAX_POWER_LEVEL,
    MIN_POWER_LEVEL,
    POWER_OPTIONS,
    power_option,
    power_level,
    OFF_STATES,
    ROOM_ID,
    STATE_ID,
    STATE_NAMES,
    TARGET_ID,
)
from .entity import DielleEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Always expose the native climate entity, even in read-only mode."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DielleClimate(coordinator, entry)])


class DielleClimate(DielleEntity, ClimateEntity):
    """Native thermostat with Dielle ventilation; flame has its own named select."""

    _attr_name = "Thermostat"
    _attr_icon = "mdi:fireplace"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # HA Core 2026.10 uses this old attribute; 2026.11 prefers native_*.
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 1
    _attr_precision = 1

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry)
        # Preserve the v0.3.0 identity to avoid creating an unnecessary duplicate
        # entity for anyone who previously enabled that version's climate entity.
        self._attr_unique_id = f"{self._device_id}_climate_experimental"

    def _value(self, register: str) -> int | None:
        reading = (self.coordinator.data or {}).get(register)
        return reading.value if reading is not None else None

    @property
    def available(self) -> bool:
        return super().available and all(
            key in (self.coordinator.data or {})
            for key in (ROOM_ID, TARGET_ID, STATE_ID)
        )

    @property
    def native_current_temperature(self) -> float | None:
        return self._value(ROOM_ID)

    @property
    def native_target_temperature(self) -> float | None:
        return self._value(TARGET_ID)

    # Backward compatibility for HA 2026.10.1 (currently installed by user).
    # HA 2026.11+ reads the native_* counterparts above.
    @property
    def current_temperature(self) -> float | None:
        return self.native_current_temperature

    @property
    def target_temperature(self) -> float | None:
        return self.native_target_temperature

    @property
    def min_temp(self) -> float:
        reading = (self.coordinator.data or {}).get(TARGET_ID)
        return (reading.lower_bound if reading and reading.lower_bound is not None
                else 10)

    @property
    def max_temp(self) -> float:
        reading = (self.coordinator.data or {}).get(TARGET_ID)
        return (reading.upper_bound if reading and reading.upper_bound is not None
                else 40)

    @property
    def hvac_mode(self) -> HVACMode | None:
        state = self._value(STATE_ID)
        if state is None:
            return None
        return HVACMode.OFF if state in OFF_STATES else HVACMode.HEAT

    @property
    def hvac_modes(self) -> list[HVACMode]:
        # Without explicit on/off authorization, the user may inspect the
        # current mode but may not select a different one from the dialog.
        if self.coordinator.allow_power:
            return [HVACMode.OFF, HVACMode.HEAT]
        current = self.hvac_mode
        return [current] if current is not None else [HVACMode.OFF, HVACMode.HEAT]

    @property
    def hvac_action(self) -> HVACAction | None:
        state = self._value(STATE_ID)
        if state is None:
            return None
        if state in OFF_STATES:
            return HVACAction.OFF
        if state == 11:
            return HVACAction.IDLE
        if state in (1, 2, 3, 4, 10):
            return HVACAction.PREHEATING
        if state in (5, 6, 13):
            return HVACAction.HEATING
        return HVACAction.IDLE

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """No interactive controls for unapproved experimental writes."""
        # Always display the measured setpoint in HA's native thermostat dial.
        # An unauthorized adjustment is explicitly rejected by async_set_temperature.
        features = ClimateEntityFeature.TARGET_TEMPERATURE
        if self.coordinator.allow_power:
            features |= ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        if self.coordinator.allow_fan:
            features |= ClimateEntityFeature.FAN_MODE
        # Expose P1-P5 / Auto as a thermostat preset without changing
        # the existing dedicated flame selector or its 2WC protocol.
        if self.coordinator.allow_flame:
            features |= ClimateEntityFeature.PRESET_MODE
        return features

    @property
    def preset_modes(self) -> list[str] | None:
        """Expose flame power P1-P5 and Auto in the thermostat dialog."""
        if not self.coordinator.allow_flame:
            return None
        return list(POWER_OPTIONS)

    @property
    def preset_mode(self) -> str | None:
        """Read the actual flame setting from the stove, never guess."""
        if not self.coordinator.allow_flame:
            return None
        level = self._value(FLAME_POWER_ID)
        if level is None or not MIN_POWER_LEVEL <= level <= MAX_POWER_LEVEL:
            return None
        return power_option(level)

    @property
    def fan_modes(self) -> list[str] | None:
        if not self.coordinator.allow_fan:
            return None
        return list(POWER_OPTIONS)

    @property
    def fan_mode(self) -> str | None:
        if not self.coordinator.allow_fan:
            return None
        level = self._value(FAN_POWER_ID)
        if level is None or not MIN_POWER_LEVEL <= level <= MAX_POWER_LEVEL:
            return None
        return power_option(level)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._value(STATE_ID)
        return {
            "etat_dielle": STATE_NAMES.get(state, str(state)) if state is not None else "Inconnu",
            "mode_de_chauffe": (power_option(self._value(FLAME_POWER_ID))
                                  if self._value(FLAME_POWER_ID) is not None else None),
            "mode_de_ventilation": (power_option(self._value(FAN_POWER_ID))
                                      if self._value(FAN_POWER_ID) is not None else None),
            "puissance_flamme_lue": self._value(FLAME_POWER_ID),
            "puissance_ventilation_lue": self._value(FAN_POWER_ID),
            "commandes_experimentales": {
                "consigne": self.coordinator.allow_setpoint,
                "marche_arret": self.coordinator.allow_power,
                "flamme": self.coordinator.allow_flame,
                "ventilation": self.coordinator.allow_fan,
            },
        }

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if not self.coordinator.allow_power:
            raise HomeAssistantError(
                "Marche/arrêt désactivé : autorisez le test local dans les options Dielle"
            )
        if hvac_mode == HVACMode.HEAT:
            await self.coordinator.turn_on()
        elif hvac_mode == HVACMode.OFF:
            await self.coordinator.turn_off()
        else:
            raise HomeAssistantError(f"Mode de chauffage non pris en charge : {hvac_mode}")

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if not self.coordinator.allow_setpoint:
            raise HomeAssistantError(
                "Consigne en lecture seule : autorisez le test local dans les options Dielle"
            )
        if "hvac_mode" in kwargs and kwargs["hvac_mode"] != self.hvac_mode:
            raise HomeAssistantError(
                "Changez d'abord le mode marche/arrêt séparément de la température"
            )
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None or not self.min_temp <= temp <= self.max_temp:
            raise HomeAssistantError("Consigne absente ou hors plage")
        await self.coordinator.set_target(temp)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Write flame P1-P5/Auto via the already validated local command."""
        if not self.coordinator.allow_flame:
            raise HomeAssistantError("Commande flamme désactivée dans les options Dielle")
        if preset_mode not in POWER_OPTIONS:
            raise HomeAssistantError(f"Puissance de flamme inconnue : {preset_mode}")
        await self.coordinator.set_power_level(
            FLAME_POWER_ID, power_level(preset_mode)
        )

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        # Never silently transform a fan-mode selection into fan output without
        # the explicit experimental-write option.
        if not self.coordinator.allow_fan:
            raise HomeAssistantError("Commande ventilation expérimentale désactivée")
        if fan_mode not in (self.fan_modes or []):
            raise HomeAssistantError("Puissance de ventilation inconnue")
        await self.coordinator.set_power_level(FAN_POWER_ID, power_level(fan_mode))

