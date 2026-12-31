"""Command-line interface for planning and validating natural-language robot commands."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .locations import LocationRegistry
from .models import PlanValidationError
from .planner import LLMPlanner, create_backend
from .validator import validate_plan


def find_default_locations() -> Path:
    """Locate locations.yaml from the installed ROS 2 package share or local source tree."""
    fallback = Path(__file__).resolve().parent.parent / 'config' / 'locations.yaml'
    try:
        from ament_index_python.packages import PackageNotFoundError, get_package_share_directory
    except ImportError:
        return fallback
    try:
        share = get_package_share_directory('llm_ros2_nav')
        candidate = Path(share) / 'config' / 'locations.yaml'
        if candidate.is_file():
            return candidate
    except PackageNotFoundError:
        pass
    return fallback


def _run_once(
    planner: LLMPlanner,
    registry: LocationRegistry,
    command: str,
    plot_path: str = '',
) -> int:
    try:
        raw_plan = planner.plan(command)
        validated = validate_plan(raw_plan, registry)
    except PlanValidationError as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, indent=2), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({'status': 'error', 'error': str(exc)}, indent=2), file=sys.stderr)
        return 1

    if plot_path:
        from .plotter import plot_plan_demo

        rejected_samples: list[tuple[str, str]] = []
        for bad_cmd in ('go to the rooftop', 'wait 500 seconds', 'go to kitchen and stop'):
            try:
                validate_plan(planner.plan(bad_cmd), registry)
            except PlanValidationError as exc:
                rejected_samples.append((bad_cmd, str(exc)))
        plot_plan_demo(registry, validated, rejected_samples, plot_path)

    print(json.dumps(validated.to_dict(), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description='Convert English commands into validated Nav2 waypoint plans.'
    )
    parser.add_argument(
        '--offline',
        action='store_true',
        help='Use the deterministic offline rule-based parser (ignores API keys).',
    )
    parser.add_argument(
        '--provider',
        default='auto',
        help='Backend provider: auto, offline, openai, or gemini (default: auto).',
    )
    parser.add_argument('--model', default='', help='Model override for LLM backends.')
    parser.add_argument(
        '--base-url',
        default='',
        help='Base URL for OpenAI-compatible APIs (e.g. Groq, Ollama, OpenRouter).',
    )
    parser.add_argument(
        '--locations',
        default='',
        help='Path to locations.yaml (defaults to the package config/locations.yaml).',
    )
    parser.add_argument(
        '--command',
        default='',
        help='Run a single command and exit. If omitted, starts an interactive prompt.',
    )
    parser.add_argument(
        '--plot',
        default='',
        help='Optional PNG path to render the validated plan and safety-rejection diagram.',
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    locations_path = Path(args.locations) if args.locations else find_default_locations()
    registry = LocationRegistry.from_yaml(locations_path)
    provider = 'offline' if args.offline else args.provider
    backend = create_backend(provider=provider, model=args.model, base_url=args.base_url)
    planner = LLMPlanner(registry, backend)

    if args.command:
        return _run_once(planner, registry, args.command, plot_path=args.plot)

    print(f'llm-ros2-navigator CLI (provider={backend.name}). Type "quit" to exit.')
    while True:
        try:
            line = input('> ').strip()
        except EOFError:
            print()
            break
        if not line:
            continue
        if line.lower() in ('quit', 'exit'):
            break
        _run_once(planner, registry, line)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
