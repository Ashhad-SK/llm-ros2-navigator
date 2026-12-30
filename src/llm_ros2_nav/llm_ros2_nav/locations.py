"""Semantic location registry loaded from YAML."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import yaml

from .models import NamedLocation

_LEADING_ARTICLE_RE = re.compile(r'^(?:the|a|an)\s+', re.IGNORECASE)
_TRAILING_PUNCT_RE = re.compile(r'[.,!?;:]+$')
_SEP_RE = re.compile(r'[\s\-]+')


def normalize_name(raw: str) -> str:
    """Normalize a location name or alias for case- and punctuation-insensitive lookup."""
    text = raw.strip().lower()
    text = _TRAILING_PUNCT_RE.sub('', text).strip()
    text = _LEADING_ARTICLE_RE.sub('', text).strip()
    text = _SEP_RE.sub('_', text)
    text = re.sub(r'_+', '_', text).strip('_')
    return text


class LocationRegistry:
    """Maps canonical location names and aliases to map-frame poses and safety limits."""

    def __init__(
        self,
        map_frame: str,
        bounds: dict[str, float],
        max_wait_sec: float,
        max_steps: int,
        locations: dict[str, NamedLocation],
    ) -> None:
        self.map_frame = map_frame
        self.bounds = {
            'x_min': float(bounds['x_min']),
            'x_max': float(bounds['x_max']),
            'y_min': float(bounds['y_min']),
            'y_max': float(bounds['y_max']),
        }
        self.max_wait_sec = float(max_wait_sec)
        self.max_steps = int(max_steps)
        self.locations = dict(locations)
        self._lookup: dict[str, NamedLocation] = {}
        for loc in self.locations.values():
            self._lookup[normalize_name(loc.name)] = loc
            for alias in loc.aliases:
                self._lookup[normalize_name(alias)] = loc

    @classmethod
    def from_yaml(cls, path: str | Path) -> LocationRegistry:
        with open(path, 'r', encoding='utf-8') as f:
            raw: dict[str, Any] = yaml.safe_load(f) or {}

        map_frame = str(raw.get('map_frame', 'map'))
        bounds = raw['bounds']
        max_wait_sec = float(raw.get('max_wait_sec', 60.0))
        max_steps = int(raw.get('max_steps', 15))

        locations: dict[str, NamedLocation] = {}
        for name, entry in (raw.get('locations') or {}).items():
            canonical = normalize_name(str(name))
            aliases = tuple(str(a) for a in (entry.get('aliases') or []))
            locations[canonical] = NamedLocation(
                name=canonical,
                x=float(entry['x']),
                y=float(entry['y']),
                yaw=float(entry.get('yaw', 0.0)),
                description=str(entry.get('description', '')),
                aliases=aliases,
            )

        return cls(
            map_frame=map_frame,
            bounds=bounds,
            max_wait_sec=max_wait_sec,
            max_steps=max_steps,
            locations=locations,
        )

    def resolve(self, name: str) -> NamedLocation | None:
        if not name:
            return None
        return self._lookup.get(normalize_name(name))

    def is_within_bounds(self, x: float, y: float) -> bool:
        return (
            self.bounds['x_min'] <= x <= self.bounds['x_max']
            and self.bounds['y_min'] <= y <= self.bounds['y_max']
        )

    def format_for_prompt(self) -> str:
        lines: list[str] = []
        for loc in self.locations.values():
            alias_str = f' (aliases: {", ".join(loc.aliases)})' if loc.aliases else ''
            desc_str = f' - {loc.description}' if loc.description else ''
            lines.append(
                f'- {loc.name}: ({loc.x:.2f}, {loc.y:.2f}, yaw={loc.yaw:.2f}){desc_str}{alias_str}'
            )
        return '\n'.join(lines)
