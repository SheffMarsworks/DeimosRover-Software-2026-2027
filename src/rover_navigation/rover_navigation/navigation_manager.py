#!/usr/bin/env python3
"""
Navigation Manager Node for ROS 2

This node exposes services to send and cancel navigation goals to Nav2, and publishes navigation status.

USAGE

Run the node:
    ros2 run rover_navigation navigation_manager

Call the 'send_goal' service from another Python script once node exists:
    import rclpy
    from rover_interfaces.srv import SendGoal

    rclpy.init()
    node = rclpy.create_node('test_client')
    client = node.create_client(SendGoal, 'send_goal')
    req = SendGoal.Request()
    req.x = 1.0
    req.y = 2.0
    req.yaw_deg = 90.0
    future = client.call_async(req)
    rclpy.spin_until_future_complete(node, future)
    print(future.result())

Call the 'cancel_goal' service from another Python script:
    import rclpy
    from rover_interfaces.srv import CancelGoal

    rclpy.init()
    node = rclpy.create_node('test_client')
    client = node.create_client(CancelGoal, 'cancel_goal')
    req = CancelGoal.Request()
    future = client.call_async(req)
    rclpy.spin_until_future_complete(node, future)
    print(future.result())

Call the 'send_goal' service from the command line:
    ros2 service call /send_goal rover_interfaces/srv/SendGoal "{x: 1.0, y: 2.0, yaw_deg: 90.0}"

Call the 'cancel_goal' service from the command line:
    ros2 service call /cancel_goal rover_interfaces/srv/CancelGoal "{}"
"""

import json
import math
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy

from builtin_interfaces.msg import Time
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener

from rover_interfaces.srv import SendGoal, CancelGoal


def yaw_to_quaternion(yaw_rad):
    """Return (z, w) of a quaternion for a planar yaw rotation in radians."""
    return math.sin(yaw_rad / 2.0), math.cos(yaw_rad / 2.0)


def make_pose_stamped(frame_id, stamp, x, y, yaw_deg):
    """Build a planar PoseStamped from x, y (meters) and yaw (degrees)."""
    qz, qw = yaw_to_quaternion(math.radians(yaw_deg))
    pose = PoseStamped()
    pose.header.frame_id = frame_id
    pose.header.stamp = stamp
    pose.pose.position.x = float(x)
    pose.pose.position.y = float(y)
    pose.pose.orientation.z = qz
    pose.pose.orientation.w = qw
    return pose


class NavigationManager(Node):
    def __init__(self):
        super().__init__('navigation_manager')
        self.cb_group = ReentrantCallbackGroup()

        self._goal_handle = None
        self._is_navigating = False

        # Initialize TF buffer & listener for SLAM map frame checks
        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, self)

        self._nav2_client = ActionClient(
            self,
            NavigateToPose,
            'navigate_to_pose',
            callback_group=self.cb_group
        )

        self._send_goal_srv = self.create_service(
            SendGoal,
            'send_goal',
            self._handle_send_goal,
            callback_group=self.cb_group
        )
        self._cancel_goal_srv = self.create_service(
            CancelGoal,
            'cancel_goal',
            self._handle_cancel_goal,
            callback_group=self.cb_group
        )

        status_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE
        )

        self._status_pub = self.create_publisher(
            String,
            'navigation_status',
            status_qos
        )

        self._publish_status('IDLE')

    def _publish_status(self, state: str, **details):
        msg = String()
        msg.data = json.dumps({'state': state, **details})
        self._status_pub.publish(msg)

    def _handle_send_goal(self, request, response):
        try:
            if self._is_navigating:
                response.success = False
                response.message = 'Rejected: A navigation goal is already active.'
                return response

            if not self._tf_buffer.can_transform('map', 'base_link', rclpy.time.Time()):
                response.success = False
                response.message = 'Rejected: SLAM map frame is not ready yet.'
                return response

            if not self._nav2_client.server_is_ready():
                response.success = False
                response.message = 'Rejected: Nav2 action server is not available.'
                return response

            goal_msg = NavigateToPose.Goal()
            goal_msg.pose = make_pose_stamped(
                frame_id='map',
                stamp=Time(sec=0, nanosec=0),
                x=request.x,
                y=request.y,
                yaw_deg=request.yaw_deg
            )

            self._is_navigating = True
            self._publish_status('PENDING')

            send_future = self._nav2_client.send_goal_async(
                goal_msg,
                feedback_callback=self._nav2_feedback_cb
            )
            send_future.add_done_callback(self._nav2_goal_response_cb)

            response.success = True
            response.message = 'Accepted: called Nav2 action.'
            return response

        except Exception as exc:
            self._is_navigating = False
            self.get_logger().error(f'Error in send_goal: {exc}')
            response.success = False
            response.message = f'Internal error: {exc}'
            return response

    def _nav2_goal_response_cb(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self._is_navigating = False
            self._goal_handle = None
            self._publish_status('REJECTED_BY_NAV2')
            return

        self._goal_handle = goal_handle
        self._publish_status('NAVIGATING')

        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._nav2_result_cb)

    def _handle_cancel_goal(self, request, response):
        if not self._is_navigating or self._goal_handle is None:
            response.success = False
            response.message = 'No active goal to cancel.'
            return response

        cancel_future = self._goal_handle.cancel_goal_async()
        cancel_future.add_done_callback(self._nav2_cancel_done_cb)

        response.success = True
        response.message = 'Cancel request sent to Nav2.'
        return response

    def _nav2_feedback_cb(self, feedback_msg):
        fb = feedback_msg.feedback
        self._publish_status(
            'NAVIGATING',
            distance_remaining=round(fb.distance_remaining, 2),
        )

    def _nav2_result_cb(self, future):
        status = future.result().status
        self._is_navigating = False
        self._goal_handle = None

        status_map = {4: 'SUCCEEDED', 5: 'CANCELED', 6: 'ABORTED'}
        self._publish_status(status_map.get(status, f'UNKNOWN_{status}'))

    def _nav2_cancel_done_cb(self, future):
        cancel_response = future.result()
        if len(cancel_response.goals_canceling) > 0:
            self._publish_status('CANCELING_CURRENT_NAV2_GOAL')
        else:
            self._publish_status('CANCEL_FAILED')


def main(args=None):
    rclpy.init(args=args)
    node = NavigationManager()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
