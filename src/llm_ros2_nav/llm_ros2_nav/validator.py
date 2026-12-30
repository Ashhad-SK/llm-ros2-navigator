"""Safety validator that resolves semantic targets into bounded map coordinates."""

from __future__ import annotations

import math

from .locations import LocationRegistry
from .models import ALLOWED_ACTIONS, NavPlan, NavStep, PlanValidationError


def validate_plan(plan: NavPlan, registry: LocationRegistry) -> NavPlan:
    """Validate and resolve a NavPlan against the LocationRegistry safety rules."""
    if not plan.steps:
        raise PlanValidationError('Plan must contain at least one step.')

    if len(plan.steps) > registry.max_steps:
        raise PlanValidationError(
            f'Plan has {len(plan.steps)} steps, exceeding max_steps={registry.max_steps}.'
        )

    actions = [step.action for step in plan.steps]
    for idx, action in enumerate(actions):
        if action not in ALLOWED_ACTIONS:
            raise PlanValidationError(
                f'Step {idx} uses unsupported action {action!r}; allowed: {ALLOWED_ACTIONS}.'
            )

    if 'stop' in actions and len(actions) > 1:
        raise PlanValidationError('Action "stop" cannot be combined with other steps.')

    validated_steps: list[NavStep] = []
    for idx, step in enumerate(plan.steps):
        if step.action == 'stop':
            validated_steps.append(NavStep(action='stop'))

        elif step.action == 'wait':
            if not math.isfinite(step.duration_sec) or step.duration_sec <= 0.0:
                raise PlanValidationError(
                    f'Step {idx} wait duration must be a finite number > 0, got {step.duration_sec!r}.'
                )
            if step.duration_sec > registry.max_wait_sec:
                raise PlanValidationError(
                    f'Step {idx} wait duration {step.duration_sec}s exceeds '
                    f'max_wait_sec={registry.max_wait_sec}s.'
                )
            validated_steps.append(NavStep(action='wait', duration_sec=float(step.duration_sec)))

        elif step.action == 'goto':
            if not step.target or not step.target.strip():
                raise PlanValidationError(f'Step {idx} "goto" requires a target location.')
            loc = registry.resolve(step.target)
            if loc is None:
                raise PlanValidationError(
                    f'Step {idx} references unknown location {step.target!r}.'
                )
            if not registry.is_within_bounds(loc.x, loc.y):
                raise PlanValidationError(
                    f'Step {idx} location {loc.name!r} at ({loc.x}, {loc.y}) is outside map bounds.'
                )
            validated_steps.append(
                NavStep(action='goto', target=loc.name, x=loc.x, y=loc.y, yaw=loc.yaw)
            )

        elif step.action == 'return_home':
            home = registry.resolve('home')
            if home is None:
                raise PlanValidationError('Location "home" is not defined in locations config.')
            if not registry.is_within_bounds(home.x, home.y):
                raise PlanValidationError(
                    f'Location "home" at ({home.x}, {home.y}) is outside map bounds.'
                )
            validated_steps.append(
                NavStep(action='goto', target=home.name, x=home.x, y=home.y, yaw=home.yaw)
            )

    return NavPlan(
        steps=validated_steps,
        raw_command=plan.raw_command,
        explanation=plan.explanation,
        provider=plan.provider,
    )
