"""ROS 2 Jazzy node bridging natural-language commands to Nav2 BasicNavigator."""

from __future__ import annotations

import json
import math
from pathlib import Path
import time
from typing import Any

from ament_index_python.packages import PackageNotFoundError, get_package_share_directory
from geometry_msgs.msg import PoseStamped
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from .locations import LocationRegistry
from .models import PlanValidationError
from .planner import LLMPlanner, create_backend
from .validator import validate_plan


def _default_locations_path() -> str:
    try:
        share = get_package_share_directory('llm_ros2_nav')
        return str(Path(share) / 'config' / 'locations.yaml')
    except PackageNotFoundError:
        return str(Path(__file__).resolve().parent.parent / 'config' / 'locations.yaml')


class LLMNavigatorNode(Node):
    """Subscribes to /nl_command, validates LLM plans, and executes them with Nav2."""

    def __init__(self) -> None:
        super().__init__('llm_navigator_node')
        self.declare_parameter('provider', 'auto')
        self.declare_parameter('model', '')
        self.declare_parameter('base_url', '')
        self.declare_parameter('locations_file', '')
        self.declare_parameter('dry_run', True)

        provider = str(self.get_parameter('provider').value)
        model = str(self.get_parameter('model').value)
        base_url = str(self.get_parameter('base_url').value)
        locations_file = str(self.get_parameter('locations_file').value) or _default_locations_path()
        self.dry_run = bool(self.get_parameter('dry_run').value)

        self.registry = LocationRegistry.from_yaml(locations_file)
        backend = create_backend(provider=provider, model=model, base_url=base_url)
        self.planner = LLMPlanner(self.registry, backend)
        self._navigator: BasicNavigator | None = None

        self.status_pub = self.create_publisher(String, '/nl_status', 10)
        self.command_sub = self.create_subscription(String, '/nl_command', self._on_command, 10)
        self.get_logger().info(
            f'llm_navigator_node ready (provider={backend.name}, dry_run={self.dry_run}, '
            f'locations={locations_file})'
        )

    def _get_navigator(self) -> BasicNavigator:
        if self._navigator is None:
            self._navigator = BasicNavigator()
            self._navigator.waitUntilNav2Active(localizer='slam_toolbox')
        return self._navigator

    def _publish_status(self, payload: dict[str, Any]) -> None:
        msg = String()
        msg.data = json.dumps(payload)
        self.status_pub.publish(msg)

    def _make_pose(self, nav: BasicNavigator, x: float, y: float, yaw: float) -> PoseStamped:
        pose = PoseStamped()
        pose.header.frame_id = self.registry.map_frame
        pose.header.stamp = nav.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.orientation.z = math.sin(yaw / 2.0)
        pose.pose.orientation.w = math.cos(yaw / 2.0)
        return pose

    def _on_command(self, msg: String) -> None:
        command = msg.data.strip()
        try:
            raw_plan = self.planner.plan(command)
            plan = validate_plan(raw_plan, self.registry)
        except PlanValidationError as exc:
            self.get_logger().warning(f'Rejected command {command!r}: {exc}')
            self._publish_status({'status': 'error', 'command': command, 'error': str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f'Planner failed for {command!r}: {exc}')
            self._publish_status({'status': 'error', 'command': command, 'error': str(exc)})
            return

        if self.dry_run:
            self.get_logger().info(f'Dry-run plan for {command!r}: {json.dumps(plan.to_dict())}')
            self._publish_status({'status': 'planned', 'plan': plan.to_dict()})
            return

        self._publish_status({'status': 'executing', 'plan': plan.to_dict()})
        try:
            nav = self._get_navigator()
            for step in plan.steps:
                if step.action == 'stop':
                    nav.cancelTask()
                    self._publish_status({'status': 'succeeded', 'action': 'stop'})
                    return
                if step.action == 'wait':
                    self.get_logger().info(f'Waiting {step.duration_sec:.1f}s')
                    time.sleep(step.duration_sec)
                    continue
                if step.action == 'goto':
                    assert step.x is not None and step.y is not None and step.yaw is not None
                    self.get_logger().info(f'Navigating to {step.target} ({step.x}, {step.y})')
                    nav.goToPose(self._make_pose(nav, step.x, step.y, step.yaw))
                    while not nav.isTaskComplete():
                        time.sleep(0.1)
                    if nav.getResult() != TaskResult.SUCCEEDED:
                        self._publish_status({
                            'status': 'failed',
                            'step': step.to_dict(),
                            'error': f'Nav2 did not succeed navigating to {step.target}',
                        })
                        return
            self._publish_status({'status': 'succeeded', 'plan': plan.to_dict()})
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f'Execution failed: {exc}')
            self._publish_status({'status': 'failed', 'error': str(exc)})


def main(args: list[str] | None = None) -> None:
    rclpy.init(args=args)
    node = LLMNavigatorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
