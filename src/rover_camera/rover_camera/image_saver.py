"""Save the latest camera frame to disk when a key is pressed.

Run while camera_feed is publishing:
    ros2 run rover_camera image_saver
Press any key (for example space) in this terminal to save a frame. Ctrl+C quits.
Files are named <datetime>_image.jpg, for example 2026-11-30_21-16-05-123_image.jpg.
"""

from datetime import datetime
import os
import sys
import termios
import threading
import tty

import cv2
from cv_bridge import CvBridge
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image


class ImageSaver(Node):
    """Keep the latest frame from the camera topic and save it on request."""

    def __init__(self):
        super().__init__('image_saver')
        self.declare_parameter('topic', '/camera/image_raw')
        self.declare_parameter('save_dir', '~/rover_images')
        self.topic = self.get_parameter('topic').value
        self.save_dir = os.path.abspath(
            os.path.expanduser(self.get_parameter('save_dir').value))

        self.bridge = CvBridge()
        self.lock = threading.Lock()
        self.latest = None
        self.create_subscription(Image, self.topic, self.on_image, qos_profile_sensor_data)
        self.get_logger().info(f'Listening on {self.topic}, saving to {self.save_dir}')

    def on_image(self, msg):
        """Remember the newest frame; nothing is written to disk here."""
        with self.lock:
            self.latest = msg

    def save(self):
        """Save the newest frame as <datetime>_image.jpg and return its path."""
        with self.lock:
            msg = self.latest
        if msg is None:
            self.get_logger().warning(f'No image received on {self.topic} yet, nothing saved.')
            return None

        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        os.makedirs(self.save_dir, exist_ok=True)
        stamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S-%f')[:-3]  # to milliseconds
        path = os.path.join(self.save_dir, f'{stamp}_image.jpg')
        if not cv2.imwrite(path, frame):
            self.get_logger().error(f'Could not save image to {path}')
            return None
        self.get_logger().info(f'Image saved: {path}')
        return path


def watch_keys(node):
    """Save a frame each time a key is pressed in this terminal."""
    while rclpy.ok():
        key = sys.stdin.read(1)
        if not key:  # input closed
            return
        node.save()


def main(args=None):
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    node = ImageSaver()

    old_settings = None
    if sys.stdin.isatty():
        # Read single key presses without waiting for Enter; Ctrl+C still works.
        old_settings = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())
        threading.Thread(target=watch_keys, args=(node,), daemon=True).start()
        node.get_logger().info('Press any key (for example space) to save a frame, '
                               'Ctrl+C to quit.')
    else:
        node.get_logger().warning('No terminal attached, so key presses cannot be read.')

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        print(f'{node.get_name()} received a shutdown request (Ctrl+C).')
    finally:
        if old_settings is not None:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()