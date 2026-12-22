"""Native, device-bound views of the pellet accounting package entities.

Only UI-facing read-only mirrors live here. Historical totals, price history,
and Granuleo accounting remain in the HA package so an upgrade preserves its
existing entity IDs and statistics. No stove protocol writes are added.
"""
from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass


@dataclass(frozen=True)
class PelletMetric:
    key: str
    name: str
    source: str
    unit: str | None = None
    icon: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    decimals: int = 2
    text: bool = False


PELLET_METRICS = (
    PelletMetric("pellets_rate", "Débit de granulés", "sensor.dielle_granules_debit", "kg/h", "mdi:fire", state_class=SensorStateClass.MEASUREMENT),
    PelletMetric("pellets_day", "Granulés aujourd'hui", "sensor.dielle_granules_jour", "kg", "mdi:calendar-today", ),
    PelletMetric("pellets_month", "Granulés ce mois", "sensor.dielle_granules_mois", "kg", "mdi:calendar-month", ),
    PelletMetric("pellets_total", "Granulés cumulés", "sensor.dielle_granules_total", "kg", "mdi:counter", ),
    PelletMetric("pellets_bags", "Sacs consommés", "sensor.dielle_granules_sacs", "sacs", "mdi:sack"),
    PelletMetric("pellets_bags_day", "Sacs aujourd'hui", "sensor.dielle_granules_sacs_jour", "sacs", "mdi:sack"),
    PelletMetric("pellets_bags_month", "Sacs ce mois", "sensor.dielle_granules_sacs_mois", "sacs", "mdi:sack"),
    PelletMetric("pellets_cost_hour", "Coût horaire", "sensor.dielle_granules_cout_horaire", "€/h", "mdi:currency-eur", state_class=SensorStateClass.MEASUREMENT),
    PelletMetric("pellets_cost_day", "Coût aujourd'hui", "sensor.dielle_granules_cout_jour", "EUR", "mdi:currency-eur", device_class=SensorDeviceClass.MONETARY),
    PelletMetric("pellets_cost_month", "Coût ce mois", "sensor.dielle_granules_cout_mois", "EUR", "mdi:currency-eur", device_class=SensorDeviceClass.MONETARY),
    PelletMetric("pellets_cost_total", "Coût cumulé", "sensor.dielle_granules_cout_total", "EUR", "mdi:currency-eur", device_class=SensorDeviceClass.MONETARY),
)


def parse_metric_value(raw: str, metric: PelletMetric) -> float | str | None:
    """Don't convert unavailable sources to zero; avoid false consumption."""
    if raw in ("unknown", "unavailable", "", "none"):
        return None
    if metric.text:
        return "Initialisé" if raw == "on" else "Non initialisé" if raw == "off" else None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not -float("inf") < value < float("inf"):
        return None
    return round(value, metric.decimals)
