from pathlib import Path

from llm_ros2_nav.locations import LocationRegistry, normalize_name

CONFIG_PATH = Path(__file__).resolve().parent.parent / 'config' / 'locations.yaml'


def test_normalize_name():
    assert normalize_name('  The Pantry! ') == 'pantry'
    assert normalize_name('Loading-Bay') == 'loading_bay'
    assert normalize_name('a   South   Aisle.') == 'south_aisle'


def test_from_yaml_and_alias_resolution():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    assert registry.map_frame == 'map'
    assert 'kitchen' in registry.locations

    kitchen = registry.resolve('the pantry')
    assert kitchen is not None
    assert kitchen.name == 'kitchen'
    assert kitchen.x == 2.5

    dock = registry.resolve('Loading-Dock')
    assert dock is not None
    assert dock.name == 'loading_dock'

    bay = registry.resolve('bay')
    assert bay is not None
    assert bay.name == 'loading_dock'

    assert registry.resolve('mars') is None
    assert registry.resolve('') is None


def test_bounds_check():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    assert registry.is_within_bounds(0.0, 0.0)
    assert registry.is_within_bounds(5.5, -4.5)
    assert not registry.is_within_bounds(6.0, 0.0)
    assert not registry.is_within_bounds(0.0, -5.0)


def test_format_for_prompt():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    text = registry.format_for_prompt()
    assert 'home' in text
    assert 'kitchen' in text
    assert 'pantry' in text
    assert 'loading_dock' in text
