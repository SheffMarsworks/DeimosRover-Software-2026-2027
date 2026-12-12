#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
source /opt/livox_ws/install/setup.bash
cd /workspace/rover
if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then
    rosdep init
fi
rosdep update --rosdistro humble
apt-get update
rosdep install --from-paths src --ignore-src -y --rosdistro humble
colcon build --symlink-install --executor sequential
echo 'Build complete. Open a new desktop terminal, or run: source install/setup.bash'
