"""
Find ArUco markers in the camera feed and print their IDs.

Subscribes to camera images (sensor_msgs/Image), prints a line when a
marker comes into view or leaves it, and can show a debug window and save
snapshots with every marker outlined and labelled with its ID.
"""

from datetime import datetime
import os
import time

from cv_bridge import CvBridge, CvBridgeError
import cv2
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from rover_aruco.detection import DEFAULT_DICTIONARY, draw_markers, MarkerDetector

WINDOW_NAME = 'ArUco markers'


class ArucoDetector(Node):
    """Detects markers in each camera frame and reports changes."""

    def __init__(self):
        super().__init__('aruco_detector')
        self.declare_parameter('image_topic', 'camera/image_raw')
        self.declare_parameter('dictionary', DEFAULT_DICTIONARY)
        self.declare_parameter('show_window', True)
        self.declare_parameter('save_dir', '')
        self.declare_parameter('lost_after', 1.0)

        image_topic = self.get_parameter('image_topic').value
        dictionary = self.get_parameter('dictionary').value
        self.show_window = self.get_parameter('show_window').value
        self.save_dir = os.path.expanduser(self.get_parameter('save_dir').value)
        # Seconds a marker must be out of view before it counts as lost, so
        # one missed frame doesn't print "lost" then "found" again
        self.lost_after = self.get_parameter('lost_after').value

        self.detector = MarkerDetector(dictionary)  # ValueError if dictionary is wrong
        self.bridge = CvBridge()
        self.last_seen = {}  # marker ID -> time it was last in view

        if self.show_window and not (os.environ.get('DISPLAY')
                                     or os.environ.get('WAYLAND_DISPLAY')):
            self.get_logger().warn('No display found, so no debug window')
            self.show_window = False
        if self.save_dir:
            os.makedirs(self.save_dir, exist_ok=True)

        # Sensor data QoS (best effort) can receive from both reliable and
        # best effort camera publishers
        self.subscription = self.create_subscription(
            Image, image_topic, self.on_image, qos_profile_sensor_data)
        self.no_image_timer = self.create_timer(5.0, self.warn_no_images)

        self.get_logger().info(
            f'Looking for {dictionary} markers on {self.subscription.topic_name}')
        if self.save_dir:
            self.get_logger().info(f'Saving snapshots to {self.save_dir}')

    def warn_no_images(self):
        self.get_logger().warn(
            f'No images on {self.subscription.topic_name} yet. Is the camera node running?')

    def on_image(self, msg):
        if self.no_image_timer is not None:
            self.no_image_timer.cancel()
            self.no_image_timer = None
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except CvBridgeError as e:
            self.get_logger().warn(f'Could not convert image: {e}',
                                   throttle_duration_sec=5.0)
            return

        markers = self.detector.detect(frame)
        now = time.monotonic()

        found = []
        for marker in markers:
            if marker.id not in self.last_seen:
                found.append(marker)
            self.last_seen[marker.id] = now
        lost = sorted(i for i, seen in self.last_seen.items() if now - seen > self.lost_after)
        for marker_id in lost:
            del self.last_seen[marker_id]

        for marker in found:
            self.get_logger().info(f'Found marker ID {marker.id} at pixel {marker.center}')
        for marker_id in lost:
            self.get_logger().info(f'Lost marker ID {marker_id}')

        if not (self.show_window or (found and self.save_dir)):
            return
        annotated = draw_markers(frame, markers)
        if found and self.save_dir:
            self.save_snapshot(annotated, markers)
        if self.show_window:
            cv2.imshow(WINDOW_NAME, annotated)
            cv2.waitKey(1)

    def save_snapshot(self, image, markers):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]
        ids = '-'.join(str(m.id) for m in markers)
        path = os.path.join(self.save_dir, f'{stamp}_ids_{ids}.jpg')
        if cv2.imwrite(path, image):
            self.get_logger().info(f'Saved snapshot {path}')
        else:
            self.get_logger().warn(f'Could not save snapshot {path}')


def main(args=None):
    rclpy.init(args=args)
    node = None
    exit_code = 0
    try:
        node = ArucoDetector()
        rclpy.spin(node)
    except ValueError as e:
        # Bad dictionary name
        rclpy.logging.get_logger('aruco_detector').error(str(e))
        exit_code = 1
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        cv2.destroyAllWindows()
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
    return exit_code


if __name__ == '__main__':
    main()
