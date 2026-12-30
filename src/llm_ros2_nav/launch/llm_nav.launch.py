"""Launch the llm_navigator_node with configurable backend and dry_run safety flag."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription([
        DeclareLaunchArgument('provider', default_value='auto'),
        DeclareLaunchArgument('model', default_value=''),
        DeclareLaunchArgument('base_url', default_value=''),
        DeclareLaunchArgument('dry_run', default_value='true'),
        DeclareLaunchArgument('locations_file', default_value=''),
        Node(
            package='llm_ros2_nav',
            executable='llm_navigator_node',
            name='llm_navigator_node',
            output='screen',
            parameters=[{
                'provider': LaunchConfiguration('provider'),
                'model': LaunchConfiguration('model'),
                'base_url': LaunchConfiguration('base_url'),
                'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
                'locations_file': LaunchConfiguration('locations_file'),
            }],
        ),
    ])
