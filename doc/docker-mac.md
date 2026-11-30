# Docker on Apple Silicon Mac

This development setup uses Ubuntu 22.04 ARM64, ROS 2 Humble, Gazebo Fortress,
and an XFCE desktop accessed through noVNC. No Mac X server is required.
It uses software OpenGL rendering; Gazebo cameras and GPU LiDAR still require
a working renderer and can be slow. This setup needs runtime verification on Docker.

## Start

Install Docker Desktop for Apple Silicon and open it. In the Mac terminal:

```bash
cd /Users/yanki/Desktop/mw/DeimosRover-Software-2026-2027
docker compose up --build -d
docker compose exec rover rover-build
```

The first image build and dependency download can take a while.
Open http://localhost:6080/vnc.html and click Connect. Open a terminal inside
that desktop (Applications > Terminal Emulator), then run:

```bash
ros2 launch rover_bringup simulation.launch.py world:=empty mode:=teleop
```

Use the keyboard terminal that opens inside the browser desktop to drive.
Start with the empty world before trying `world:=warehouse` or `mode:=slam`.
Other world files may also need Fortress plugin compatibility fixes.

## Development

Edit source files on the Mac as usual; the repository is mounted in the container.
Rebuild with `docker compose exec rover rover-build`, then open a new desktop
terminal before relaunching so it sources the updated installation.
Linux build/install/log output and Gazebo's download cache use Docker volumes.

```bash
# Logs
docker compose logs --tail=100 rover

# Shell inside the running Linux desktop environment
docker compose exec rover bash

# In that shell, check the running simulation
ros2 control list_controllers
ros2 topic hz /clock
ros2 topic hz /lidar/points

# Stop from the Mac terminal; preserve build and cache volumes
docker compose down
```

The browser desktop has no password and is published only on Mac localhost.
Keep the Compose port binding on `127.0.0.1`.
If Gazebo exits, inspect its terminal output and test `glxinfo -B` in the desktop.
Confirm LiDAR messages arrive before relying on SLAM. Software rendering may
be inadequate for complex worlds or real-time sensor workloads.
