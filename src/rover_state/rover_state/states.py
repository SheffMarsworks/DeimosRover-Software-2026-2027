"""The allowed rover states and the QoS used on /rover/state, shared by both nodes."""

from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rover_interfaces.msg import RoverState

# Missions from the ARC'27 manual v.1 (details and page numbers in the README).
# The order here is the order of the picker menu.
MISSIONS = {
    RoverState.MISSION_NONE: 'Not in a mission',
    RoverState.MISSION_TECHNICAL_CHECKIN: 'Technical check-in before the missions',
    RoverState.MISSION_SCIENCE: 'Science Mission: soil samples from two sites',
    RoverState.MISSION_NIGHT: 'Night Mission: UV-glowing rock and laser analysis',
    RoverState.MISSION_AUTONOMOUS: 'Autonomous Mission: no team contact, tasks over RSCP',
    RoverState.MISSION_COLLABORATION: 'Collaboration Mission: lunar-base tasks with other teams',
}

# One control mode per activity light colour (manual p13)
CONTROL_MODES = {
    RoverState.CONTROL_DISARMED: 'Disarmed (light red)',
    RoverState.CONTROL_REMOTE: 'Remote controlled by the base crew (light green)',
    RoverState.CONTROL_AUTONOMOUS: 'Driving itself (light yellow)',
}

# Latched: a node that subscribes later still gets the current state straight away
STATE_QOS = QoSProfile(
    depth=1,
    reliability=ReliabilityPolicy.RELIABLE,
    durability=DurabilityPolicy.TRANSIENT_LOCAL,
)
