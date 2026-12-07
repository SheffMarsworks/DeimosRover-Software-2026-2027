import os

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import LaunchConfigurationEquals
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    config_dir = os.path.join(
        get_package_share_directory("rover_controller"), "config"
    )
    use_sim_time = LaunchConfiguration("use_sim_time")

    use_sim_time_arg = DeclareLaunchArgument(
        name="use_sim_time", default_value="True", description="Use simulated time"
    )

    joy_source_arg = DeclareLaunchArgument(
        name="joy_source",
        default_value="gamepad_bridge",
        choices=["gamepad_bridge", "joy_node"],
        description=(
            "Where /joy comes from: gamepad_bridge (WSL, controller on Windows "
            "streamed by windows_gamepad_sender.py) or joy_node (controller "
            "plugged into native Linux)"
        ),
    )

    joy_teleop = Node(
        package="joy_teleop",
        executable="joy_teleop",
        parameters=[
            os.path.join(config_dir, "joy_teleop.yaml"),
            {"use_sim_time": use_sim_time},
        ],
    )

    joy_node = Node(
        package="joy",
        executable="joy_node",
        name="joystick",
        parameters=[
            os.path.join(config_dir, "joy_config.yaml"),
            {"use_sim_time": use_sim_time},
        ],
        condition=LaunchConfigurationEquals("joy_source", "joy_node"),
    )

    gamepad_bridge = Node(
        package="rover_gamepad",
        executable="gamepad_bridge",
        name="gamepad_bridge",
        output="screen",
        parameters=[{"use_sim_time": use_sim_time}],
        condition=LaunchConfigurationEquals("joy_source", "gamepad_bridge"),
    )

    return LaunchDescription(
        [
            use_sim_time_arg,
            joy_source_arg,
            joy_teleop,
            joy_node,
            gamepad_bridge,
        ]
    )