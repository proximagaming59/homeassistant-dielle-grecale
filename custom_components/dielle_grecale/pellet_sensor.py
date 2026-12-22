"""Expose YAML pellet stats inside the real Dielle Grecale device registry."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event

from .entity import DielleEntity
from .granules import PELLET_METRICS, PelletMetric, parse_metric_value


class DiellePelletMirror(DielleEntity, SensorEntity):
    """Mirror a package sensor with the exact same parent Dielle device_info."""

    def __init__(self, coordinator, entry, metric: PelletMetric):
        super().__init__(coordinator, entry)
        self.metric = metric
        self._attr_unique_id = f"{self._device_id}_{metric.key}_view"
        self._attr_name = metric.name
        self._attr_icon = metric.icon
        self._attr_native_unit_of_measurement = metric.unit
        self._attr_device_class = metric.device_class
        self._attr_state_class = metric.state_class
        self._attr_suggested_display_precision = metric.decimals

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [self.metric.source], self._source_changed
            )
        )

    @callback
    def _source_changed(self, event) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        # Accounting and price can remain available when the stove is offline.
        source = self.hass.states.get(self.metric.source)
        return source is not None and parse_metric_value(source.state, self.metric) is not None

    @property
    def native_value(self):
        source = self.hass.states.get(self.metric.source)
        return parse_metric_value(source.state, self.metric) if source else None


def pellet_mirrors(coordinator, entry):
    return [DiellePelletMirror(coordinator, entry, metric) for metric in PELLET_METRICS]
