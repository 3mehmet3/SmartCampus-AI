"""SQLAlchemy models: the 12 tables of architecture.md §5, rule_changes and maket_samples."""

from app.models.automation import AutomationDecision, AutomationRule, RuleChange
from app.models.base import Base
from app.models.classroom import Classroom
from app.models.device import Device, DeviceStateHistory, ManualOverride
from app.models.energy import EnergyConsumption
from app.models.llm import LLMInteraction
from app.models.maket import MaketSample
from app.models.occupancy import OccupancyPeriod
from app.models.schedule import Schedule
from app.models.sensor import Sensor, SensorReading

__all__ = [
    "AutomationDecision",
    "AutomationRule",
    "Base",
    "Classroom",
    "Device",
    "DeviceStateHistory",
    "EnergyConsumption",
    "LLMInteraction",
    "MaketSample",
    "ManualOverride",
    "OccupancyPeriod",
    "RuleChange",
    "Schedule",
    "Sensor",
    "SensorReading",
]
