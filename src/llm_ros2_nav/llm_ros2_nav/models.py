"""Pure-Python data models for natural-language navigation plans."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ALLOWED_ACTIONS = ('goto', 'wait', 'return_home', 'stop')


class PlanValidationError(ValueError):
    """Raised when a generated navigation plan fails safety or schema checks."""


@dataclass(frozen=True)
class NamedLocation:
    name: str
    x: float
    y: float
    yaw: float
    description: str = ''
    aliases: tuple[str, ...] = ()


@dataclass
class NavStep:
    action: str
    target: str | None = None
    duration_sec: float = 0.0
    x: float | None = None
    y: float | None = None
    yaw: float | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {'action': self.action}
        if self.target is not None:
            data['target'] = self.target
        if self.duration_sec:
            data['duration_sec'] = self.duration_sec
        if self.x is not None:
            data['x'] = self.x
        if self.y is not None:
            data['y'] = self.y
        if self.yaw is not None:
            data['yaw'] = self.yaw
        return data


@dataclass
class NavPlan:
    steps: list[NavStep]
    raw_command: str
    explanation: str = ''
    provider: str = ''

    def to_dict(self) -> dict[str, Any]:
        return {
            'raw_command': self.raw_command,
            'provider': self.provider,
            'explanation': self.explanation,
            'steps': [step.to_dict() for step in self.steps],
        }
