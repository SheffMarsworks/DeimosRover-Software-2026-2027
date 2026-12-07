"""
Tests for lidar_feed that need no LiDAR.

Starts lidar_feed as a separate process, publishes fake Livox output and checks
what comes out. Run from the workspace root after building and sourcing:
    python3 -m pytest -v src/rover_lidar/test/test_lidar_feed.py
"""

import os
import signal
import subprocess
import time
import uuid

import pytest
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu, PointCloud2, PointField


@pytest.fixture
def env():
    # Isolate from any other ROS graph on the machine.
    e = dict(os.environ)
    e['ROS_DOMAIN_ID'] = str(100 + uuid.uuid4().int % 100)
    os.environ['ROS_DOMAIN_ID'] = e['ROS_DOMAIN_ID']
    return e


@pytest.fixture
def node(env):
    rclpy.init()
    n = rclpy.create_node(f'lidar_test_{uuid.uuid4().hex[:6]}')
    yield n
    n.destroy_node()
    rclpy.shutdown()


def start_feed(env, *params):
    args = ['ros2', 'run', 'rover_lidar', 'lidar_feed', '--ros-args']
    for p in params:
        args += ['-p', p]
    return subprocess.Popen(args, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            start_new_session=True)


def stop(proc):
    os.killpg(proc.pid, signal.SIGINT)
    try:
        out, _ = proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
    return proc.returncode, out


def fake_cloud(n_points=100):
    msg = PointCloud2()
    msg.header.frame_id = 'livox_frame'
    msg.header.stamp.sec = 1234
    msg.header.stamp.nanosec = 5678
    msg.height = 1
    msg.width = n_points
    msg.fields = [PointField(name=c, offset=4 * i, datatype=PointField.FLOAT32, count=1)
                  for i, c in enumerate(['x', 'y', 'z', 'intensity'])]
    msg.point_step = 16
    msg.row_step = 16 * n_points
    msg.is_dense = True
    msg.data = bytes(range(256)) * (16 * n_points // 256) + bytes(16 * n_points % 256)
    return msg


def run_until(node, cond, timeout, tick=None):
    end = time.time() + timeout
    while time.time() < end and not cond():
        if tick:
            tick()
        rclpy.spin_once(node, timeout_sec=0.05)
    return cond()


def test_relays_points_with_lidar_link_frame(env, node):
    got = []
    node.create_subscription(PointCloud2, '/lidar/points', got.append, qos_profile_sensor_data)
    pub = node.create_publisher(PointCloud2, '/livox/lidar', 10)
    proc = start_feed(env)
    try:
        sent = fake_cloud()
        assert run_until(node, lambda: got, 15, tick=lambda: pub.publish(sent)), \
            'no message on /lidar/points'
        out = got[0]
        assert out.header.frame_id == 'lidar_link'
        assert (out.header.stamp.sec, out.header.stamp.nanosec) == (1234, 5678)
        assert out.width == sent.width and bytes(out.data) == bytes(sent.data)
        assert [f.name for f in out.fields] == ['x', 'y', 'z', 'intensity']
    finally:
        code, log = stop(proc)
    assert 'LiDAR connected' in log
    assert code == 0, log


def test_relays_imu(env, node):
    got = []
    node.create_subscription(Imu, '/lidar/imu', got.append, qos_profile_sensor_data)
    pub = node.create_publisher(Imu, '/livox/imu', 10)
    proc = start_feed(env)
    try:
        imu = Imu()
        imu.header.frame_id = 'livox_frame'
        imu.linear_acceleration.z = 1.0
        assert run_until(node, lambda: got, 15, tick=lambda: pub.publish(imu))
        assert got[0].header.frame_id == 'lidar_link'
        assert got[0].linear_acceleration.z == 1.0
    finally:
        stop(proc)


def test_warns_when_no_lidar(env, node):
    proc = start_feed(env, 'timeout_s:=1.0')
    time.sleep(4)
    code, log = stop(proc)
    assert 'No LiDAR data yet' in log
    assert code == 0, log


def test_custom_topics_and_frame(env, node):
    got = []
    node.create_subscription(PointCloud2, '/test/out', got.append, qos_profile_sensor_data)
    pub = node.create_publisher(PointCloud2, '/test/in', 10)
    proc = start_feed(env, 'input_points_topic:=/test/in', 'points_topic:=/test/out',
                      'frame_id:=my_lidar')
    try:
        assert run_until(node, lambda: got, 15, tick=lambda: pub.publish(fake_cloud(10)))
        assert got[0].header.frame_id == 'my_lidar'
    finally:
        stop(proc)
