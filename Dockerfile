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

COPY docker/start-desktop.sh /usr/local/bin/start-rover-desktop
COPY docker/build-workspace.sh /usr/local/bin/rover-build
RUN chmod +x /usr/local/bin/start-rover-desktop /usr/local/bin/rover-build \
    && printf '\nsource /opt/ros/humble/setup.bash\nif [ -f /workspace/rover/install/setup.bash ]; then source /workspace/rover/install/setup.bash; fi\ncd /workspace/rover\n' >> /root/.bashrc

ENV DISPLAY=:1 \
    LIBGL_ALWAYS_SOFTWARE=1 \
    QT_X11_NO_MITSHM=1
WORKDIR /workspace/rover
EXPOSE 6080
CMD ["/usr/local/bin/start-rover-desktop"]
