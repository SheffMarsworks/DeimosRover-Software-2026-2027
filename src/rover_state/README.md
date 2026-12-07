# rover_state

Publishes which mission the rover is in and how it's being controlled, on one topic: `/rover/state`. A terminal picker (`state_picker`) changes it.


Mission details come from the **ARC'27 manual v.1** (page numbers below).
NOTE: This package was created using v1, will need updating when v.2 (13 Dec 2026) and v.3 (24 Jan 2027) come out.

## Interface

- **Topic** `/rover/state`, type `rover_interfaces/msg/RoverState`
- **Service** `/rover/set_state`, type `rover_interfaces/srv/SetRoverState`

`RoverState` has two fields:

- `mission`: which mission is running
- `control_mode`: how the rover is controlled

They're separate because the activity light only depends on the control mode, not on the mission.

- The state starts as `mission=none`, `control_mode=disarmed`.
- It's published whenever it changes, and again every second.
- The topic is **latched** (`TRANSIENT_LOCAL`), so a node that starts later gets the current state straight away. Subscribers need the same QoS to get this (see "Using it in another node").

The allowed values are constants in the message, e.g. `RoverState.MISSION_SCIENCE` and `RoverState.CONTROL_REMOTE`. Use those instead of typing the strings.

## Control modes

The three modes match the three activity light colours (manual p13). The light must blink at 1 Hz from the start to the end of every mission.

- `disarmed`: not moving, safe. This is the default. **Light: red**
- `remote`: driven by the base crew. **Light: green**
- `autonomous`: driving itself. **Light: yellow**

## Missions

### `none`
Not in a mission. Outside missions the rover may only be driven at walking speed, by the team (p13).

### `technical_checkin`
Check-in before the missions. The rover must:
- drive at least 5 m and turn 360° by remote control;
- be stopped remotely over RSCP;
- show the activity light in every mode;
- press a button on a panel.

(pp14–15)

### `science`
Mars Field, 30 min.

- Survey the landing site.
- Drill and seal soil samples (at least 10 cm deep and 10 g) at two sites, with onboard measurements.
- Return to the airlock and photograph a "mystery" rock.

Mostly remote control. At the solar conjunction point the rover either waits 5 min or drives itself to the second site (pp26–31).

### `night`
Mars Field, after sunset, 15 min.

Find the rock that glows under UV and carry it to the Sample Analysis Chamber. Run the laser analysis, photograph the result and return to the airlock (pp32–33).

### `autonomous`
Moon Field, 30 min. Fully autonomous, and the team can't communicate with the rover. Tasks and coordinates arrive over RSCP:

1. Find a magnetic rock.
2. Decode a Morse beacon on a hill.
3. Pick up the micro rover and deploy it at the right lava tube.
4. Relay the battery reading the micro rover finds.

Set this state **before** the mission starts, because nobody can talk to the rover during it (pp34–37).

### `collaboration`
Moon Field, 10-minute rounds over 3–4 hours. Rovers from different teams work together on lunar-base tasks:
- sensors;
- cleaning a solar panel;
- replacing a pipe;
- refuelling;
- installing an antenna;
- swapping an RTG with the micro rover.

(pp38–41)

## How to use it

Build (from the workspace root):

```bash
colcon build --packages-select rover_interfaces rover_state
source install/setup.bash
```

Start the publisher (on the rover):

```bash
ros2 run rover_state state_publisher
```

Pick a state (in another terminal, after `source install/setup.bash`):

```bash
ros2 run rover_state state_picker
```

- Type a mission number, a control letter (`d`, `r`, `a`), or both. For example, `3 r` means science + remote.
- `q` quits.
- The current choice is marked with `*`.

To manually set state without the state picker:

```bash
ros2 topic echo /rover/state
ros2 service call /rover/set_state rover_interfaces/srv/SetRoverState "{mission: science, control_mode: remote}"
ros2 service call /rover/set_state rover_interfaces/srv/SetRoverState "{control_mode: disarmed}"
```

The last command changes only one field. An unknown value is rejected and the state stays as it was.

## Using it in another node

```python
from rover_interfaces.msg import RoverState
from rover_state.states import STATE_QOS

self.create_subscription(RoverState, '/rover/state', self.on_state, STATE_QOS)

def on_state(self, msg):
    if msg.control_mode == RoverState.CONTROL_AUTONOMOUS:
        ...
```