from pathlib import Path

import pytest

from llm_ros2_nav.locations import LocationRegistry
from llm_ros2_nav.models import NamedLocation, NavPlan, NavStep, PlanValidationError
from llm_ros2_nav.validator import validate_plan

CONFIG_PATH = Path(__file__).resolve().parent.parent / 'config' / 'locations.yaml'


def test_valid_plan_resolves_aliases_and_return_home():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    plan = NavPlan(
        raw_command='go to the pantry, wait 3s, return home',
        steps=[
            NavStep(action='goto', target='the pantry'),
            NavStep(action='wait', duration_sec=3.0),
            NavStep(action='return_home'),
        ],
    )
    out = validate_plan(plan, registry)
    assert len(out.steps) == 3
    assert out.steps[0].action == 'goto'
    assert out.steps[0].target == 'kitchen'
    assert (out.steps[0].x, out.steps[0].y, out.steps[0].yaw) == (2.5, 0.0, 0.0)
    assert out.steps[1].action == 'wait'
    assert out.steps[1].duration_sec == 3.0
    assert out.steps[2].action == 'goto'
    assert out.steps[2].target == 'home'
    assert (out.steps[2].x, out.steps[2].y, out.steps[2].yaw) == (0.0, 0.0, 0.0)


def test_reject_empty_plan():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError, match='at least one step'):
        validate_plan(NavPlan(steps=[], raw_command='nothing'), registry)


def test_reject_too_many_steps():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    steps = [NavStep(action='wait', duration_sec=1.0) for _ in range(registry.max_steps + 1)]
    with pytest.raises(PlanValidationError, match='exceeding max_steps'):
        validate_plan(NavPlan(steps=steps, raw_command='loop'), registry)


def test_reject_unknown_action():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError, match='unsupported action'):
        validate_plan(NavPlan(steps=[NavStep(action='fly')], raw_command='fly'), registry)


def test_reject_unknown_location():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError, match='unknown location'):
        validate_plan(
            NavPlan(steps=[NavStep(action='goto', target='rooftop')], raw_command='go to rooftop'),
            registry,
        )


def test_reject_out_of_bounds_location():
    loc = NamedLocation(name='outside', x=99.0, y=0.0, yaw=0.0)
    registry = LocationRegistry(
        map_frame='map',
        bounds={'x_min': -5.0, 'x_max': 5.0, 'y_min': -5.0, 'y_max': 5.0},
        max_wait_sec=10.0,
        max_steps=5,
        locations={'outside': loc},
    )
    with pytest.raises(PlanValidationError, match='outside map bounds'):
        validate_plan(
            NavPlan(steps=[NavStep(action='goto', target='outside')], raw_command='go outside'),
            registry,
        )


@pytest.mark.parametrize('duration', [0.0, -2.0, 999.0, float('nan')])
def test_reject_invalid_wait(duration):
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError):
        validate_plan(
            NavPlan(steps=[NavStep(action='wait', duration_sec=duration)], raw_command='wait'),
            registry,
        )


def test_reject_stop_combined_with_other_steps():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError, match='cannot be combined'):
        validate_plan(
            NavPlan(
                steps=[NavStep(action='goto', target='kitchen'), NavStep(action='stop')],
                raw_command='go to kitchen and stop',
            ),
            registry,
        )
