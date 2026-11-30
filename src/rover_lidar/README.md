# rover_lidar

Gets the Livox Mid-360 feed into ROS 2 on the same topic and frame the Gazebo LiDAR uses, so
SLAM (`rover_slam`, which reads `/lidar/points`) works unchanged on the real sensor.

```
Mid-360 --Ethernet/UDP--> livox_ros_driver2 --/livox/lidar--> lidar_feed --/lidar/points--> SLAM
                                            --/livox/imu---->            --/lidar/imu
```

| | |
|---|---|
| Node / executable | `lidar_feed` |
| Subscribes | `/livox/lidar` (`sensor_msgs/msg/PointCloud2`), `/livox/imu` (`sensor_msgs/msg/Imu`) |
| Publishes | `/lidar/points` (`sensor_msgs/msg/PointCloud2`), `/lidar/imu` (`sensor_msgs/msg/Imu`) |
| Frame | `lidar_link` (from the URDF) |
| QoS | Sensor data (best effort, depth 5). `reliable:=true` gives reliable output |

The node keeps the driver's timestamps and only changes `frame_id`. It logs when the
LiDAR connects and warns if no data arrives for `timeout_s` seconds.

## Handling the sensor (please read)

- The sensor and its cable stay in the GP.
- The cable has a screw-on M12 connector. **Do not twist or rotate the cable while it's plugged
  into the sensor.** Turn only the knurled locking ring. Unplug it the same way.
- Connect the cable to the sensor first, then the Ethernet to the laptop, then power last.
  The Mid-360 needs 9–27 V DC, so check the supply before switching it on.
- Don't touch the dome window. Put the sensor down on its base, never on the dome.

## One-time setup (Ubuntu 22.04 + Humble)

The driver isn't on apt, so build Livox-SDK2 and livox_ros_driver2 from source:

```bash
# Livox SDK2
git clone https://github.com/Livox-SDK/Livox-SDK2.git ~/Livox-SDK2
cd ~/Livox-SDK2 && mkdir -p build && cd build && cmake .. && make -j && sudo make install

# Driver, built next to this workspace's packages
cd <workspace>/src
git clone https://github.com/Livox-SDK/livox_ros_driver2.git
cd livox_ros_driver2 && ./build.sh humble
```

`livox_ros_driver2/` is a separate repo, so don't commit it here.

## Networking

The Mid-360 has a fixed IP: **192.168.1.1XX**, where XX is the last two digits of its serial
number (on the label). Example: serial ending `...12` gives `192.168.1.112`.

Give the laptop's Ethernet port a static IP on the same subnet, for example `192.168.1.50/24`:

```bash
nmcli con add type ethernet ifname <eth-iface> con-name livox ipv4.method manual ipv4.addresses 192.168.1.50/24
nmcli con up livox
ping 192.168.1.1XX
```

Use native Ubuntu. On WSL2, turn on mirrored networking. Docker Desktop on macOS can't
receive the sensor's UDP stream.

## Build and run

```bash
colcon build --symlink-install --packages-select rover_lidar
. install/setup.bash

# Driver + relay
ros2 launch rover_lidar lidar_feed.launch.py lidar_ip:=192.168.1.1XX host_ip:=192.168.1.50

# Relay only (driver started some other way)
ros2 launch rover_lidar lidar_feed.launch.py driver:=false
ros2 run rover_lidar lidar_feed
```

## Check output

```bash
ros2 topic hz /lidar/points                      # about 10 Hz
ros2 topic echo --once /lidar/points --field header
ros2 topic hz /lidar/imu                         # about 200 Hz
rviz2                                            # Fixed frame: lidar_link, add PointCloud2 /lidar/points
```

To run SLAM on the real sensor, start the robot description (for TF) and
`rover_slam`, which already reads `/lidar/points`.

## Parameters

| Parameter | Default | Meaning |
|---|---|---|
| `input_points_topic` | `/livox/lidar` | Driver point cloud topic |
| `input_imu_topic` | `/livox/imu` | Driver IMU topic |
| `points_topic` | `/lidar/points` | Output point cloud topic |
| `imu_topic` | `/lidar/imu` | Output IMU topic |
| `frame_id` | `lidar_link` | Frame written into output headers |
| `relay_imu` | `true` | Also relay the built-in IMU |
| `timeout_s` | `2.0` | Warn after this long with no clouds |
| `reliable` | `false` | Reliable instead of best-effort output |

## Tests

No hardware needed. The test publishes fake clouds on `/livox/lidar`:

```bash
python3 -m pytest -v src/rover_lidar/test/test_lidar_feed.py
```
