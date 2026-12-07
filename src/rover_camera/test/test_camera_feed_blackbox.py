"""
Black-box tests for the rover_camera camera_feed node.

Written only from src/rover_camera/README.md, without reading the node's code. Each test starts
camera_feed as a separate process and checks what it publishes.

Run in WSL from the workspace root, after building and sourcing:
    python3 -m pytest -v -s src/rover_camera/test/test_camera_feed_blackbox.py

Camera tests need the camera attached to WSL as the README describes
(usbipd attach --wsl Ubuntu-22.04 --busid <id>) and pointed at a lit scene. They are skipped
when CAMERA_DEVICE doesn't exist.

Environment variables:
    CAMERA_DEVICE   camera device path (default /dev/video0)
    CAMERA_NAME     text expected in that device's V4L2 name (default C922)
    CAMERA_HOTPLUG  set to 1 to run the unplug/re-plug test (run with -s and follow the prompts)
"""

import os
import signal
import subprocess
import tempfile
import time
from types import SimpleNamespace
import uuid

import cv2
import numpy as np
import pytest
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image

CAMERA_DEVICE = os.environ.get('CAMERA_DEVICE', '/dev/video0')
CAMERA_NAME = os.environ.get('CAMERA_NAME', 'C922')
HOTPLUG = os.environ.get('CAMERA_HOTPLUG') == '1'

DEFAULT_FPS = 15
# Placeholder rate from the README: fps / (fps // 2)
PLACEHOLDER_HZ = DEFAULT_FPS / (DEFAULT_FPS // 2)

# The tests pass their own fallback_image: a solid colour no real scene produces, so a
# placeholder frame can be told apart from a live one.
PLACEHOLDER_BGR = (255, 0, 255)

def needs_camera(test):
    """Mark a test as manual (needs the real camera) and skip it when the camera is missing."""
    test = pytest.mark.skipif(
        not os.path.exists(CAMERA_DEVICE),
        reason=f'{CAMERA_DEVICE} not found: attach the camera to WSL with usbipd (see README)',
    )(test)
    return pytest.mark.manual(test)


# ---------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------

class CameraFeed:
    """Run camera_feed as its own process with the given ROS parameters."""

    def __init__(self, default_topic=False, **params):
        if not default_topic:
            params.setdefault('topic', f'/blackbox_cam_{uuid.uuid4().hex[:8]}')
        self.topic = params.get('topic', '/camera/image_raw')
        args = ['ros2', 'run', 'rover_camera', 'camera_feed', '--ros-args']
        for key, value in params.items():
            if isinstance(value, bool):
                value = str(value).lower()
            args += ['-p', f'{key}:={value}']
        # Output goes to a file so a chatty node can never block on a full pipe
        self.log = tempfile.TemporaryFile(mode='w+')
        self.proc = subprocess.Popen(
            args, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        self.output = ''
        self.exit_code = None

    def running(self):
        return self.proc.poll() is None

    def stop(self, timeout=10.0):
        """Send Ctrl+C (SIGINT) and return the exit code, or None if it had to be killed."""
        if self.running():
            os.killpg(self.proc.pid, signal.SIGINT)
        try:
            self.exit_code = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()
            self.exit_code = None
        self.log.seek(0)
        self.output = self.log.read()
        self.log.close()
        return self.exit_code

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.exit_code is None and not self.log.closed:
            self.stop()


def collect(ros, topic, seconds, reliable=True, until=None):
    """
    Subscribe to topic for up to `seconds`, returning [(wall_time, monotonic_time, msg)].

    Stops early once until(received_so_far) is true.
    """
    reliability = ReliabilityPolicy.RELIABLE if reliable else ReliabilityPolicy.BEST_EFFORT
    got = []
    sub = ros.create_subscription(
        Image, topic, lambda m: got.append((time.time(), time.monotonic(), m)),
        QoSProfile(depth=10, reliability=reliability))
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end and not (until and until(got)):
            rclpy.spin_once(ros, timeout_sec=0.05)
    finally:
        ros.destroy_subscription(sub)
    return got


def to_bgr(msg):
    """Image message -> (height, width, 3) uint8 array."""
    rows = np.frombuffer(bytes(msg.data), np.uint8).reshape(msg.height, msg.step)
    return rows[:, :msg.width * 3].reshape(msg.height, msg.width, 3)


def colour_stats(msg):
    """Return (mean colour, per-channel std dev) of an Image message."""
    pixels = to_bgr(msg).reshape(-1, 3).astype(np.float32)
    return pixels.mean(axis=0), pixels.std(axis=0)


def is_placeholder(msg):
    colour, spread = colour_stats(msg)
    return spread.max() < 8 and np.abs(colour - PLACEHOLDER_BGR).max() < 25


def last_is_live(got):
    return bool(got) and not is_placeholder(got[-1][2])


def last_is_placeholder(got):
    return bool(got) and is_placeholder(got[-1][2])


def rate_hz(got):
    if len(got) < 2:
        return 0.0
    return (len(got) - 1) / (got[-1][1] - got[0][1])


def wait_for_publisher(ros, topic, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        infos = ros.get_publishers_info_by_topic(topic)
        if infos:
            return infos
        rclpy.spin_once(ros, timeout_sec=0.1)
    return []


def raw_camera_fps(width=640, height=480, fps=DEFAULT_FPS, seconds=5):
    """Measure the camera's own frame rate with OpenCV (no ROS) as a baseline for the node."""
    cap = cv2.VideoCapture(CAMERA_DEVICE, cv2.CAP_V4L2)
    try:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, fps)
        warm_up_end = time.monotonic() + 2
        while time.monotonic() < warm_up_end:
            cap.read()
        count, start = 0, time.monotonic()
        while time.monotonic() - start < seconds:
            ok, _ = cap.read()
            count += ok
        return count / (time.monotonic() - start)
    finally:
        cap.release()


def camera_gives_frames(timeout=5.0):
    """Check the camera delivers frames on its own; it can't while another program holds it."""
    cap = cv2.VideoCapture(CAMERA_DEVICE, cv2.CAP_V4L2)
    try:
        end = time.monotonic() + timeout
        while cap.isOpened() and time.monotonic() < end:
            if cap.read()[0]:
                return True
        return False
    finally:
        cap.release()


def make_test_video(path, seconds=30, fps=15, size=(320, 240)):
    """Write a video of a solid blue-green background with a moving white square."""
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*'MJPG'), fps, size)
    assert writer.isOpened(), 'OpenCV could not create the test video'
    w, h = size
    for i in range(seconds * fps):
        frame = np.full((h, w, 3), (200, 120, 0), np.uint8)
        x = (i * 4) % (w - 40)
        frame[100:140, x:x + 40] = 255
        writer.write(frame)
    writer.release()


# ---------------------------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------------------------

@pytest.fixture(scope='module')
def ros():
    rclpy.init()
    node = rclpy.create_node('camera_feed_blackbox_test')
    yield node
    node.destroy_node()
    if rclpy.ok():  # Ctrl+C during a test has already shut rclpy down
        rclpy.shutdown()


@pytest.fixture(scope='module')
def fallback_image(tmp_path_factory):
    path = tmp_path_factory.mktemp('fallback') / 'magenta.jpg'
    cv2.imwrite(str(path), np.full((48, 64, 3), PLACEHOLDER_BGR, np.uint8))
    return str(path)


@pytest.fixture(scope='module')
def camera_free():
    """Fail early and clearly if the camera is busy, instead of blaming the node."""
    if not os.path.exists(CAMERA_DEVICE):
        pytest.skip(f'{CAMERA_DEVICE} not found: attach the camera to WSL with usbipd')
    if not camera_gives_frames():
        pytest.fail(f'{CAMERA_DEVICE} gives no frames even without the node. Is another program '
                    'using it (a running camera_feed, rqt_image_view)? Stop it and run again')


@pytest.fixture(scope='module')
def live(ros, fallback_image, camera_free):
    """Run the node on the real camera once; several tests check the result."""
    feed = CameraFeed(source=CAMERA_DEVICE, fallback_image=fallback_image)
    with feed:
        startup = collect(ros, feed.topic, 20, until=last_is_live)
        frames = collect(ros, feed.topic, 6) if last_is_live(startup) else []
        still_running = feed.running()
        exit_code = feed.stop()
    return SimpleNamespace(startup=startup, frames=frames, still_running=still_running,
                           exit_code=exit_code, output=feed.output)


@pytest.fixture(scope='module')
def no_camera(ros, fallback_image):
    """Run the node with a camera number that doesn't exist (README example: device_index:=9)."""
    feed = CameraFeed(device_index=9, fallback_image=fallback_image, frame_id='blackbox_frame')
    with feed:
        startup = collect(ros, feed.topic, 10, until=lambda got: bool(got))
        frames = collect(ros, feed.topic, 6)
        publishers = ros.get_publishers_info_by_topic(feed.topic)
        subscriptions = ros.get_subscriber_names_and_types_by_node('camera_feed', '/')
        still_running = feed.running()
        exit_code = feed.stop()
    return SimpleNamespace(startup=startup, frames=frames, publishers=publishers,
                           subscriptions=subscriptions, still_running=still_running,
                           exit_code=exit_code, output=feed.output)


# ---------------------------------------------------------------------------------------------
# Camera: is a real feed reaching ROS?
# ---------------------------------------------------------------------------------------------

@needs_camera
def test_device_is_the_rover_camera():
    """The device under test is the rover camera, not e.g. the laptop's own webcam."""
    with open(f'/sys/class/video4linux/{os.path.basename(CAMERA_DEVICE)}/name') as f:
        name = f.read().strip()
    assert CAMERA_NAME.lower() in name.lower(), f'{CAMERA_DEVICE} is "{name}"'


@needs_camera
def test_device_is_readable_by_this_user():
    """Without this every live test fails, because nothing (the node included) can open it."""
    assert os.access(CAMERA_DEVICE, os.R_OK | os.W_OK), (
        f'{CAMERA_DEVICE} exists but this user cannot open it. Run '
        '"sudo usermod -aG video $USER", then "wsl --shutdown" and re-attach the camera')


@needs_camera
def test_live_frame_arrives(live):
    assert live.startup, 'node published nothing within 20 s'
    assert last_is_live(live.startup), \
        'node only published the placeholder for 20 s: it never got frames from the camera'


@needs_camera
def test_live_feed_has_no_placeholder_frames(live):
    placeholders = sum(is_placeholder(m) for _, _, m in live.frames)
    assert live.frames, 'no frames received after the first live frame'
    assert placeholders == 0, f'{placeholders}/{len(live.frames)} frames were the placeholder'


@needs_camera
def test_live_rate_matches_fps(live):
    """
    The node publishes at fps, or as fast as the camera itself delivers if that is lower.

    Through WSL's USB link the C922 manages only ~7.5 fps at 640x480 (15 at 320x240), so the
    camera's own rate is measured first and the node is judged against it.
    """
    hz = rate_hz(live.frames)
    camera_hz = raw_camera_fps()
    expected = min(DEFAULT_FPS, camera_hz)
    print(f'\nnode {hz:.1f} Hz, camera alone {camera_hz:.1f} fps, fps param {DEFAULT_FPS}',
          flush=True)
    assert camera_hz > 0, 'camera gave no frames on its own, so there is nothing to compare'
    assert hz >= 0.8 * expected, f'node {hz:.1f} Hz is slower than the camera ({expected:.1f})'
    assert hz <= 1.3 * DEFAULT_FPS, f'node {hz:.1f} Hz is faster than fps={DEFAULT_FPS}'


@needs_camera
def test_live_message_format(live):
    assert live.frames
    for _, _, msg in live.frames:
        assert msg.encoding == 'bgr8'
        assert (msg.width, msg.height) == (640, 480)
        assert msg.step == msg.width * 3
        assert len(msg.data) == msg.step * msg.height
        assert msg.header.frame_id == 'camera_link'


@needs_camera
def test_live_image_is_not_black(live):
    """Frames have real brightness and detail (camera must face a lit scene)."""
    assert live.frames
    stats = [colour_stats(m) for _, _, m in live.frames[::5]]
    brightness = float(np.median([colour.mean() for colour, _ in stats]))
    detail = float(np.median([spread.mean() for _, spread in stats]))
    assert brightness > 15, f'median brightness {brightness:.1f}/255: image is (nearly) black'
    assert detail > 8, f'median std dev {detail:.1f}: image is (nearly) a flat colour'


@needs_camera
def test_live_feed_is_not_frozen(live):
    """Consecutive frames differ, as real sensor frames always do."""
    imgs = [to_bgr(m).astype(np.int16) for _, _, m in live.frames]
    assert len(imgs) >= 10
    unique = len({img.tobytes() for img in imgs})
    diffs = [float(np.abs(a - b).mean()) for a, b in zip(imgs, imgs[1:])]
    assert unique >= 0.8 * len(imgs), f'only {unique}/{len(imgs)} distinct frames'
    assert np.median(diffs) > 0.1, 'consecutive frames are identical: feed is frozen'


@needs_camera
def test_stamps_are_publish_time(live):
    assert live.frames
    stamps = [m.header.stamp.sec + m.header.stamp.nanosec * 1e-9 for _, _, m in live.frames]
    assert all(b > a for a, b in zip(stamps, stamps[1:])), 'stamps are not increasing'
    for (wall, _, _), stamp in zip(live.frames, stamps):
        assert abs(wall - stamp) < 1.0, f'stamp is {wall - stamp:.2f} s from publish time'


@needs_camera
def test_ctrl_c_exits_cleanly_and_releases_camera(live):
    assert live.still_running, 'node exited by itself while streaming'
    assert live.exit_code == 0, f'exit code {live.exit_code} after Ctrl+C:\n{live.output[-2000:]}'
    assert 'Traceback' not in live.output, live.output[-2000:]
    cap = cv2.VideoCapture(CAMERA_DEVICE, cv2.CAP_V4L2)
    try:
        ok, _ = cap.read()
    finally:
        cap.release()
    assert ok, 'camera could not be opened again after the node exited'


@needs_camera
def test_requested_resolution_and_fps(ros, fallback_image, camera_free):
    with CameraFeed(source=CAMERA_DEVICE, fallback_image=fallback_image,
                    width=320, height=240, fps=10) as feed:
        collect(ros, feed.topic, 20, until=last_is_live)
        frames = collect(ros, feed.topic, 6)
    assert frames
    assert {(m.width, m.height) for _, _, m in frames} == {(320, 240)}
    hz = rate_hz(frames)
    assert 6 <= hz <= 13, f'{hz:.1f} Hz, expected ~10'


@needs_camera
def test_unsupported_resolution_still_gives_live_feed(ros, fallback_image, camera_free):
    """
    Request 500x500, which the C922 doesn't offer.

    The README doesn't say what should happen, so this only requires a usable live feed and
    reports the size and rate the node actually published.
    """
    with CameraFeed(source=CAMERA_DEVICE, fallback_image=fallback_image,
                    width=500, height=500) as feed:
        startup = collect(ros, feed.topic, 20, until=last_is_live)
        frames = collect(ros, feed.topic, 6) if last_is_live(startup) else []
        still_running = feed.running()
    sizes = sorted({(m.width, m.height) for _, _, m in frames})
    print(f'\n500x500 requested -> published {sizes} at {rate_hz(frames):.1f} Hz', flush=True)
    assert still_running, f'node exited:\n{feed.output[-2000:]}'
    assert last_is_live(startup), 'only the placeholder was published for 500x500'
    assert not any(is_placeholder(m) for _, _, m in frames)
    for _, _, msg in frames:
        assert msg.step == msg.width * 3
        assert len(msg.data) == msg.step * msg.height
    colour, spread = colour_stats(frames[-1][2])
    assert colour.mean() > 15 and spread.mean() > 8, 'frames are black or a flat colour'


@needs_camera
def test_defaults_publish_camera_on_camera_image_raw(ros, fallback_image, camera_free):
    """With no device parameters the node uses /dev/video0 and the default topic."""
    if CAMERA_DEVICE != '/dev/video0':
        pytest.skip('device_index 0 is /dev/video0, but the camera is elsewhere')
    assert not wait_for_publisher(ros, '/camera/image_raw', timeout=2), \
        'something is already publishing /camera/image_raw: stop it first'
    with CameraFeed(default_topic=True, fallback_image=fallback_image) as feed:
        assert feed.topic == '/camera/image_raw'
        startup = collect(ros, feed.topic, 20, until=last_is_live)
    assert last_is_live(startup), 'no live frames on /camera/image_raw with default settings'
    assert startup[-1][2].header.frame_id == 'camera_link'


@needs_camera
@pytest.mark.skipif(not HOTPLUG, reason='set CAMERA_HOTPLUG=1 and run with -s to test unplugging')
def test_unplug_and_replug_without_restart(ros, fallback_image):
    """
    Unplug: placeholder within 5 s of the last live frame (author sees ~2 s).

    Re-plug: live frames within 15 s of the camera device reappearing (retry_period_s is 2).
    You get up to 2 minutes to do each step.
    """
    with CameraFeed(source=CAMERA_DEVICE, fallback_image=fallback_image) as feed:
        assert last_is_live(collect(ros, feed.topic, 20, until=last_is_live)), 'no live feed'

        print('\n>>> UNPLUG the camera now (Windows: usbipd detach --busid <id>)', flush=True)
        got = collect(ros, feed.topic, 120, until=last_is_placeholder)
        assert last_is_placeholder(got), 'node never switched to the placeholder'
        last_live = max(t for _, t, m in got if not is_placeholder(m))
        switch_s = got[-1][1] - last_live
        print(f'>>> placeholder {switch_s:.1f} s after the last live frame', flush=True)
        assert switch_s <= 5, f'took {switch_s:.1f} s to switch to the placeholder'
        assert feed.running(), 'node exited when the camera was unplugged'

        print('>>> PLUG IT BACK IN (Windows: usbipd attach --wsl Ubuntu-22.04 --busid <id>)',
              flush=True)
        end = time.monotonic() + 120
        while not os.path.exists(CAMERA_DEVICE) and time.monotonic() < end:
            time.sleep(0.1)
        assert os.path.exists(CAMERA_DEVICE), f'{CAMERA_DEVICE} never came back'
        back = time.monotonic()
        got = collect(ros, feed.topic, 15, until=last_is_live)
        assert last_is_live(got), 'no live frames within 15 s of the camera coming back'
        print(f'>>> live again {got[-1][1] - back:.1f} s after the device reappeared',
              flush=True)
        assert feed.running()


# ---------------------------------------------------------------------------------------------
# No camera: placeholder, parameters and interface (no hardware needed)
# ---------------------------------------------------------------------------------------------

def test_starting_without_camera_is_not_an_error(no_camera):
    assert no_camera.startup, 'nothing published with no camera'
    assert no_camera.still_running, f'node exited with no camera:\n{no_camera.output[-2000:]}'


def test_no_camera_publishes_only_the_placeholder(no_camera):
    assert no_camera.frames
    assert all(is_placeholder(m) for _, _, m in no_camera.frames), \
        'a frame that is not the fallback_image was published with no camera'


def test_placeholder_rate_is_about_2hz(no_camera):
    hz = rate_hz(no_camera.frames)
    assert 0.7 * PLACEHOLDER_HZ <= hz <= 1.3 * PLACEHOLDER_HZ, \
        f'{hz:.2f} Hz, expected ~{PLACEHOLDER_HZ:.2f}'


def test_placeholder_message_format(no_camera):
    for _, _, msg in no_camera.frames:
        assert msg.encoding == 'bgr8'
        assert msg.step == msg.width * 3
        assert len(msg.data) == msg.step * msg.height


def test_frame_id_parameter(no_camera):
    assert {m.header.frame_id for _, _, m in no_camera.frames} == {'blackbox_frame'}


def test_qos_is_reliable_by_default(no_camera):
    assert no_camera.publishers, 'no publisher found on the topic'
    assert no_camera.publishers[0].qos_profile.reliability == ReliabilityPolicy.RELIABLE


def test_subscribes_to_no_topics(no_camera):
    topics = {name for name, _ in no_camera.subscriptions} - {'/parameter_events', '/clock'}
    assert not topics, f'node subscribes to {topics}'


def test_ctrl_c_exits_cleanly_without_camera(no_camera):
    assert no_camera.exit_code == 0, \
        f'exit code {no_camera.exit_code} after Ctrl+C:\n{no_camera.output[-2000:]}'
    assert 'Traceback' not in no_camera.output, no_camera.output[-2000:]


def test_reliable_false_gives_best_effort(ros, fallback_image):
    with CameraFeed(device_index=9, fallback_image=fallback_image, reliable=False) as feed:
        infos = wait_for_publisher(ros, feed.topic)
        frames = collect(ros, feed.topic, 5, reliable=False)
    assert infos, 'no publisher found on the topic'
    assert infos[0].qos_profile.reliability == ReliabilityPolicy.BEST_EFFORT
    assert frames, 'a best-effort subscriber received nothing'


def test_video_file_source(ros, fallback_image, tmp_path):
    video = str(tmp_path / 'test.avi')
    make_test_video(video)
    with CameraFeed(source=video, fallback_image=fallback_image) as feed:
        startup = collect(ros, feed.topic, 15, until=last_is_live)
    assert last_is_live(startup), 'only the placeholder was published for a video file source'
    colour = to_bgr(startup[-1][2]).reshape(-1, 3).mean(axis=0)
    assert np.abs(colour - (200, 120, 0)).max() < 40, f'frame colour {colour} is not the video'
