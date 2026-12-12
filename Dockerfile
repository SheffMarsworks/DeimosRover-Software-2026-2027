FROM ros:humble-ros-base-jammy

SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-colcon-common-extensions python3-rosdep \
    xfce4 xfce4-terminal dbus-x11 gnome-terminal \
    tigervnc-standalone-server novnc websockify x11-utils \
    libgl1-mesa-dri libgl1-mesa-glx mesa-utils \
    ros-humble-rviz2 ros-humble-xacro ros-humble-robot-state-publisher \
    ros-humble-joint-state-publisher-gui ros-humble-ros-gz \
    ros-humble-ign-ros2-control ros-humble-controller-manager \
    ros-humble-ros2-controllers ros-humble-ros2controlcli \
    ros-humble-twist-stamper ros-humble-teleop-twist-keyboard \
    ros-humble-joy ros-humble-joy-teleop ros-humble-imu-tools \
    ros-humble-rtabmap-ros \
    && rm -rf /var/lib/apt/lists/*

# Livox Mid-360 support (see src/rover_lidar/README.md). Neither the SDK nor the ROS 2
# driver is packaged for apt, so build both from pinned releases. The driver lives in its
# own overlay (/opt/livox_ws) so it isn't part of the rover workspace or its git repo.
ARG LIVOX_SDK2_VERSION=v1.3.1
ARG LIVOX_DRIVER2_VERSION=1.2.6
RUN apt-get update && apt-get install -y --no-install-recommends \
    git cmake ros-humble-pcl-conversions libpcl-dev libapr1-dev \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch "${LIVOX_SDK2_VERSION}" \
        https://github.com/Livox-SDK/Livox-SDK2.git /tmp/Livox-SDK2 \
    && cmake -S /tmp/Livox-SDK2 -B /tmp/Livox-SDK2/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /tmp/Livox-SDK2/build -j"$(nproc)" \
    && cmake --install /tmp/Livox-SDK2/build \
    && ldconfig && rm -rf /tmp/Livox-SDK2
RUN git clone --depth 1 --branch "${LIVOX_DRIVER2_VERSION}" \
        https://github.com/Livox-SDK/livox_ros_driver2.git /opt/livox_ws/src/livox_ros_driver2 \
    && cd /opt/livox_ws/src/livox_ros_driver2 \
    && cp -f package_ROS2.xml package.xml && cp -rf launch_ROS2 launch \
    && cd /opt/livox_ws && source /opt/ros/humble/setup.bash \
    && colcon build --cmake-args -DROS_EDITION=ROS2 -DDISTRO_ROS=humble -DCMAKE_BUILD_TYPE=Release \
    && rm -rf build log

COPY docker/start-desktop.sh /usr/local/bin/start-rover-desktop
COPY docker/build-workspace.sh /usr/local/bin/rover-build
RUN chmod +x /usr/local/bin/start-rover-desktop /usr/local/bin/rover-build \
    && printf '\nsource /opt/ros/humble/setup.bash\nsource /opt/livox_ws/install/setup.bash\nif [ -f /workspace/rover/install/setup.bash ]; then source /workspace/rover/install/setup.bash; fi\ncd /workspace/rover\n' >> /root/.bashrc

ENV DISPLAY=:1 \
    LIBGL_ALWAYS_SOFTWARE=1 \
    QT_X11_NO_MITSHM=1
WORKDIR /workspace/rover
EXPOSE 6080
CMD ["/usr/local/bin/start-rover-desktop"]
