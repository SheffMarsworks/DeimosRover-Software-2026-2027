# Current mission and control mode of the rover, published on /rover/state.

# Allowed values for mission
string MISSION_NONE=none
string MISSION_TECHNICAL_CHECKIN=technical_checkin
string MISSION_SCIENCE=science
string MISSION_NIGHT=night
string MISSION_AUTONOMOUS=autonomous
string MISSION_COLLABORATION=collaboration

# Allowed values for control_mode, one per activity light colour (ARC'27 manual p13):
# disarmed = red, remote = green, autonomous = yellow
string CONTROL_DISARMED=disarmed
string CONTROL_REMOTE=remote
string CONTROL_AUTONOMOUS=autonomous

std_msgs/Header header
string mission
string control_mode
