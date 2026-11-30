#!/usr/bin/env python3
"""
Terminal menu for picking the rover's mission and control mode.

Shows the current state from /rover/state and changes it by calling /rover/set_state.
Needs state_publisher to be running.

Usage:
    ros2 run rover_state state_picker
"""

import time

import rclpy
from rclpy.node import Node
from rover_interfaces.msg import RoverState
from rover_interfaces.srv import SetRoverState

from rover_state.states import CONTROL_MODES, MISSIONS, STATE_QOS

# What to type in the menu: numbers for missions, first letters for control modes
MISSION_KEYS = {str(i): mission for i, mission in enumerate(MISSIONS, start=1)}
CONTROL_KEYS = {mode[0]: mode for mode in CONTROL_MODES}  # d, r, a


class StatePicker(Node):

    def __init__(self):
        super().__init__('state_picker')
        self.current = None  # last RoverState received
        self.create_subscription(RoverState, 'rover/state', self.on_state, STATE_QOS)
        self.client = self.create_client(SetRoverState, 'rover/set_state')

    def on_state(self, msg):
        self.current = msg

    def spin_for(self, seconds):
        """Process incoming messages for a short time, so self.current is up to date."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(self, timeout_sec=0.05)

    def request(self, mission, control_mode):
        """Call /rover/set_state and return (success, message)."""
        future = self.client.call_async(
            SetRoverState.Request(mission=mission, control_mode=control_mode))
        rclpy.spin_until_future_complete(self, future, timeout_sec=3.0)
        if not future.done():
            return False, 'no reply from state_publisher'
        return future.result().success, future.result().message


def parse_choice(text):
    """
    Turn menu input like "3", "r" or "3 r" into (mission, control_mode).

    A part that wasn't typed comes back as '' (keep the current value).
    Returns None if the input isn't valid.
    """
    mission, control_mode = '', ''
    for token in text.lower().split():
        if token in MISSION_KEYS and not mission:
            mission = MISSION_KEYS[token]
        elif token in CONTROL_KEYS and not control_mode:
            control_mode = CONTROL_KEYS[token]
        else:
            return None
    if not mission and not control_mode:
        return None
    return mission, control_mode


def print_menu(current):
    if current is None:
        print('\nCurrent state: unknown (nothing received on /rover/state yet)')
    else:
        print(f'\nCurrent state: mission={current.mission}, '
              f'control_mode={current.control_mode}')

    print('\nMissions')
    for key, mission in MISSION_KEYS.items():
        mark = '*' if current and current.mission == mission else ' '
        print(f' {mark} {key}  {mission:<18} {MISSIONS[mission]}')

    print('\nControl modes')
    for key, mode in CONTROL_KEYS.items():
        mark = '*' if current and current.control_mode == mode else ' '
        print(f' {mark} {key}  {mode:<18} {CONTROL_MODES[mode]}')

    print('\nType a mission number, a control letter, or both (e.g. "3 r"). q quits.')


def run(node):
    while not node.client.wait_for_service(timeout_sec=1.0):
        print('Waiting for /rover/set_state: is "ros2 run rover_state state_publisher" running?')

    while True:
        node.spin_for(0.3)
        print_menu(node.current)
        text = input('> ').strip()
        if text.lower() in ('q', 'quit', 'exit'):
            return

        choice = parse_choice(text)
        if choice is None:
            print('Not a valid choice. Example: "3 r" = science + remote.')
            continue

        success, message = node.request(*choice)
        print(('OK: ' if success else 'Rejected: ') + message)


def main():
    rclpy.init()
    node = StatePicker()
    try:
        run(node)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
