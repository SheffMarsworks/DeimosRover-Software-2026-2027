#!/usr/bin/env python3
"""
Publish the rover's current mission and control mode on /rover/state.

The state starts as mission=none, control_mode=disarmed and changes only through the
/rover/set_state service (e.g. from state_picker). It is re-published every second.

Usage:
    ros2 run rover_state state_publisher
"""

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rover_interfaces.msg import RoverState
from rover_interfaces.srv import SetRoverState

from rover_state.states import CONTROL_MODES, MISSIONS, STATE_QOS

HEARTBEAT_PERIOD = 1.0  # seconds between re-publishing the current state


class StatePublisher(Node):

    def __init__(self):
        super().__init__('state_publisher')

        # Safe default until someone picks a state
        self.mission = RoverState.MISSION_NONE
        self.control_mode = RoverState.CONTROL_DISARMED

        self.state_pub = self.create_publisher(RoverState, 'rover/state', STATE_QOS)
        self.create_service(SetRoverState, 'rover/set_state', self.set_state)
        self.create_timer(HEARTBEAT_PERIOD, self.publish_state)

        self.publish_state()
        self.get_logger().info(
            f'Publishing /rover/state (mission={self.mission}, '
            f'control_mode={self.control_mode})')

    def set_state(self, request, response):
        """Handle a /rover/set_state call. An empty field keeps its current value."""
        mission = request.mission or self.mission
        control_mode = request.control_mode or self.control_mode

        if mission not in MISSIONS:
            response.success = False
            response.message = f'unknown mission "{mission}", valid: {", ".join(MISSIONS)}'
        elif control_mode not in CONTROL_MODES:
            response.success = False
            response.message = (f'unknown control_mode "{control_mode}", '
                                f'valid: {", ".join(CONTROL_MODES)}')
        else:
            self.mission = mission
            self.control_mode = control_mode
            self.publish_state()
            response.success = True
            response.message = f'mission={mission}, control_mode={control_mode}'

        if response.success:
            self.get_logger().info(f'State set: {response.message}')
        else:
            self.get_logger().warn(f'Rejected: {response.message}')
        return response

    def publish_state(self):
        msg = RoverState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.mission = self.mission
        msg.control_mode = self.control_mode
        self.state_pub.publish(msg)


def main():
    rclpy.init()
    node = StatePublisher()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
