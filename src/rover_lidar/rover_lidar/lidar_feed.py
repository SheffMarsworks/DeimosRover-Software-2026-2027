"""Republish the Livox Mid-360 feed on the rover's standard LiDAR topics."""

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data, QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Imu, PointCloud2


class LidarFeed(Node):
    """
    Relay the Livox driver output to /lidar/points and /lidar/imu.

    The driver publishes in its own frame ('livox_frame') on /livox/*. This node
    restamps the frame to the URDF's 'lidar_link' and uses the same topic the
    Gazebo LiDAR uses, so SLAM runs unchanged on the real sensor. It also warns
    when the sensor goes quiet, since a stalled feed is easy to miss.
    """

    def __init__(self):
        super().__init__('lidar_feed')

        self.declare_parameter('input_points_topic', '/livox/lidar')
        self.declare_parameter('input_imu_topic', '/livox/imu')
        self.declare_parameter('points_topic', '/lidar/points')
        self.declare_parameter('imu_topic', '/lidar/imu')
        self.declare_parameter('frame_id', 'lidar_link')
        self.declare_parameter('relay_imu', True)
        self.declare_parameter('timeout_s', 2.0)
        self.declare_parameter('reliable', False)

        self.frame_id = self.get_parameter('frame_id').value
        self.timeout = float(self.get_parameter('timeout_s').value)

        if self.get_parameter('reliable').value:
            out_qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.RELIABLE)
        else:
            out_qos = qos_profile_sensor_data

        self.points_pub = self.create_publisher(
            PointCloud2, self.get_parameter('points_topic').value, out_qos)
        # Livox driver publishes reliable; sensor-data (best effort) QoS accepts
        # both reliable and best-effort publishers.
        self.create_subscription(
            PointCloud2, self.get_parameter('input_points_topic').value,
            self.points_callback, qos_profile_sensor_data)

        self.imu_pub = None
        if self.get_parameter('relay_imu').value:
            self.imu_pub = self.create_publisher(
                Imu, self.get_parameter('imu_topic').value, out_qos)
            self.create_subscription(
                Imu, self.get_parameter('input_imu_topic').value,
                self.imu_callback, qos_profile_sensor_data)

        self.clouds = 0
        self.points = 0
        self.last_cloud = None
        self.receiving = False
        self.started = self.get_clock().now()
        self.stats_start = self.started
        self.create_timer(1.0, self.check_timeout)
        self.create_timer(5.0, self.report_stats)

        self.get_logger().info(
            f"Waiting for LiDAR data on '{self.get_parameter('input_points_topic').value}'.")

    def points_callback(self, msg):
        msg.header.frame_id = self.frame_id
        self.points_pub.publish(msg)
        self.clouds += 1
        self.points += msg.width * msg.height
        self.last_cloud = self.get_clock().now()
        if not self.receiving:
            self.receiving = True
            self.get_logger().info(
                f'LiDAR connected: {msg.width * msg.height} points per cloud, '
                f"fields {[f.name for f in msg.fields]}.")


    def imu_callback(self, msg):
        msg.header.frame_id = self.frame_id
        self.imu_pub.publish(msg)

    def check_timeout(self):
        now = self.get_clock().now()
        if self.last_cloud is None:
            waited = (now - self.started).nanoseconds * 1e-9
            if waited >= self.timeout:
                self.get_logger().warning(
                    'No LiDAR data yet. Check power, the Ethernet link and the '
                    'IP settings in the README.', throttle_duration_sec=10.0)
            return
        silent = (now - self.last_cloud).nanoseconds * 1e-9
        if self.receiving and silent >= self.timeout:
            self.receiving = False
            self.get_logger().warning(f'LiDAR feed stopped (no data for {silent:.1f} s).')

    def report_stats(self):
        now = self.get_clock().now()
        elapsed = (now - self.stats_start).nanoseconds * 1e-9
        if self.clouds:
            self.get_logger().debug(
                f'{self.clouds / elapsed:.1f} Hz, '
                f'{self.points // self.clouds} points per cloud')
        self.clouds = 0
        self.points = 0
        self.stats_start = now


def main(args=None):
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    node = LidarFeed()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
