"""Start the Livox Mid-360 driver and the lidar_feed relay node."""

import json
import os
import tempfile

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def write_mid360_config(context):
    """TODO Fill the Mid-360 network template with the IPs given on the command line."""
    
    
    lidar_ip = LaunchConfiguration('lidar_ip').perform(context)
    host_ip = LaunchConfiguration('host_ip').perform(context)
    template = os.path.join(
        get_package_share_directory('rover_lidar'), 'config', 'mid360_config.json')
    with open(template) as f:
        config = json.load(f)
    for key in ('cmd_data_ip', 'push_msg_ip', 'point_data_ip', 'imu_data_ip'):
        config['MID360']['host_net_info'][key] = host_ip
    config['lidar_configs'][0]['ip'] = lidar_ip
    fd, path = tempfile.mkstemp(prefix='mid360_', suffix='.json')
    with os.fdopen(fd, 'w') as f:
        json.dump(config, f, indent=2)
    return path


def launch_setup(context):
    params = os.path.join(
        get_package_share_directory('rover_lidar'), 'config', 'lidar_feed.yaml')
    actions = [
        Node(
            package='rover_lidar',
            executable='lidar_feed',
            name='lidar_feed',
            output='screen',
            parameters=[params],
        ),
    ]
    if IfCondition(LaunchConfiguration('driver')).evaluate(context):
        actions.append(Node(
            package='livox_ros_driver2',
            executable='livox_ros_driver2_node',
            name='livox_lidar_publisher',
            output='screen',
            parameters=[{
                'xfer_format': 0,        # 0 = sensor_msgs/PointCloud2 (x, y, z, intensity, ...)
                'multi_topic': 0,        # single /livox/lidar topic
                'data_src': 0,           # live sensor
                'publish_freq': 10.0,
                'output_data_type': 0,
                'frame_id': 'livox_frame',
                'user_config_path': write_mid360_config(context),
                'cmdline_input_bd_code': 'livox0000000001',
            }],
        ))
    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'driver', default_value='true',
            description='Start livox_ros_driver2. Set false to relay an existing /livox/lidar.'),
        DeclareLaunchArgument(
            'lidar_ip', default_value='192.168.1.105',
            description='Mid-360 IP: 192.168.1.1XX, XX = last two digits of the serial number '
                        '(the GP sensor is .105).'),
        DeclareLaunchArgument(
            'host_ip', default_value='192.168.1.50',
            description="This laptop's static IP on the LiDAR's Ethernet interface."),
        OpaqueFunction(function=launch_setup),
    ])
