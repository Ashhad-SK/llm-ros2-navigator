"""Headless matplotlib diagram illustrating a validated LLM-to-Nav2 plan and safety rejections."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.patches as patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .locations import LocationRegistry  # noqa: E402
from .models import NavPlan  # noqa: E402


def plot_plan_demo(
    registry: LocationRegistry,
    valid_plan: NavPlan,
    rejected_samples: list[tuple[str, str]],
    out_path: str | Path,
) -> None:
    """Render semantic warehouse zones, validated navigation path, and rejected unsafe commands."""
    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    fig, (ax, ax_info) = plt.subplots(
        1, 2, figsize=(11.2, 5.4), gridspec_kw={'width_ratios': [1.65, 1.0]}
    )
    fig.patch.set_facecolor('#101317')

    for panel in (ax, ax_info):
        panel.set_facecolor('#161b22')
        for spine in panel.spines.values():
            spine.set_color('#30363d')

    # Bounds from locations.yaml
    b = registry.bounds
    rect = patches.Rectangle(
        (b['x_min'], b['y_min']),
        b['x_max'] - b['x_min'],
        b['y_max'] - b['y_min'],
        facecolor='#1c2128', edgecolor='#8b949e', linewidth=1.6, linestyle='--', label='Safe map bounds',
    )
    ax.add_patch(rect)

    # All semantic zones
    for loc in registry.locations.values():
        ax.scatter([loc.x], [loc.y], s=110, color='#58a6ff', edgecolor='#101317', linewidth=1.2, zorder=4)
        if loc.name == 'home':
            tx, ty, ha = loc.x - 0.35, loc.y - 0.48, 'right'
        elif loc.name == 'kitchen':
            tx, ty, ha = loc.x + 0.35, loc.y + 0.48, 'left'
        else:
            tx, ty, ha = loc.x, loc.y + (0.45 if loc.y >= 0 else -0.52), 'center'
        ax.text(
            tx, ty, f'{loc.name}\n({loc.x:.1f}, {loc.y:.1f})',
            color='#e6edf3', fontsize=7.8, ha=ha, va='center', zorder=5,
        )

    # Trace validated path starting at home
    home = registry.resolve('home')
    cur_x = home.x if home else 0.0
    cur_y = home.y if home else 0.0
    step_num = 1
    for step in valid_plan.steps:
        if step.action == 'goto' and step.x is not None and step.y is not None:
            rad = 0.35 if step_num == 1 else 0.35
            ax.annotate(
                '', xy=(step.x, step.y), xytext=(cur_x, cur_y),
                arrowprops=dict(arrowstyle='->', color='#2ecc71', lw=2.3, shrinkA=10, shrinkB=10,
                                connectionstyle=f'arc3,rad={rad}'),
                zorder=6,
            )
            mx = 0.5 * (cur_x + step.x)
            my = 0.5 * (cur_y + step.y) + (0.72 if step_num == 1 else -0.78)
            ax.text(
                mx, my, f'{step_num}. goto {step.target}',
                color='#2ecc71', fontsize=8.0, fontweight='bold', ha='center',
                bbox=dict(boxstyle='round,pad=0.22', facecolor='#101317', edgecolor='#2ecc71', alpha=0.92),
                zorder=7,
            )
            cur_x, cur_y = step.x, step.y
        elif step.action == 'wait':
            ax.text(
                cur_x + 0.55, cur_y - 0.55, f'{step_num}. wait {step.duration_sec:g}s',
                color='#f5a623', fontsize=8.0, fontweight='bold', ha='left',
                bbox=dict(boxstyle='round,pad=0.22', facecolor='#101317', edgecolor='#f5a623', alpha=0.92),
                zorder=7,
            )
        step_num += 1

    ax.set_xlim(b['x_min'] - 0.8, b['x_max'] + 0.8)
    ax.set_ylim(b['y_min'] - 0.8, b['y_max'] + 0.8)
    ax.set_aspect('equal', adjustable='box')
    ax.grid(True, color='#2b323c', linewidth=0.7, alpha=0.8)
    ax.tick_params(colors='#c9d1d9')
    ax.set_xlabel('x (m) — map frame', color='#c9d1d9')
    ax.set_ylabel('y (m) — map frame', color='#c9d1d9')
    ax.set_title(f'Validated Plan: "{valid_plan.raw_command}"', color='#e6edf3', fontsize=10.5, pad=10)

    # Right info panel: validated steps + real rejected unsafe commands
    ax_info.set_xticks([])
    ax_info.set_yticks([])
    ax_info.set_title('Safety Validator Output', color='#e6edf3', fontsize=10.5, pad=10)

    y = 0.93
    ax_info.text(0.05, y, 'ACCEPTED PLAN (Nav2 Goals)', color='#2ecc71', fontsize=8.8, fontweight='bold', transform=ax_info.transAxes)
    y -= 0.06
    for i, s in enumerate(valid_plan.steps, start=1):
        if s.action == 'goto':
            line = f'{i}. goto {s.target}  -> ({s.x:.1f}, {s.y:.1f}, yaw={s.yaw:.2f})'
        elif s.action == 'wait':
            line = f'{i}. wait {s.duration_sec:g}s'
        else:
            line = f'{i}. {s.action}'
        ax_info.text(0.06, y, line, color='#e6edf3', family='monospace', fontsize=7.9, transform=ax_info.transAxes)
        y -= 0.06

    y -= 0.06
    ax_info.text(0.05, y, 'REJECTED UNSAFE COMMANDS', color='#ff5c5c', fontsize=8.8, fontweight='bold', transform=ax_info.transAxes)
    y -= 0.07
    import textwrap

    for cmd_text, reason in rejected_samples:
        ax_info.text(0.05, y, f'x "{cmd_text}"', color='#ff8b8b', family='monospace', fontsize=7.8, transform=ax_info.transAxes)
        y -= 0.048
        lines = textwrap.wrap(reason, width=44)[:2]
        for ln in lines:
            ax_info.text(0.08, y, f'-> {ln}' if ln == lines[0] else f'   {ln}', color='#c9d1d9', fontsize=7.2, transform=ax_info.transAxes)
            y -= 0.042
        y -= 0.032

    ax_info.text(
        0.05, 0.06,
        f'Provider: {valid_plan.provider}\nBounds: x[{b["x_min"]}, {b["x_max"]}], y[{b["y_min"]}, {b["y_max"]}]\n'
        f'Limits: max_steps={registry.max_steps}, max_wait={registry.max_wait_sec:g}s',
        color='#8b949e', family='monospace', fontsize=7.4, transform=ax_info.transAxes,
    )

    fig.tight_layout()
    fig.savefig(out_file, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
