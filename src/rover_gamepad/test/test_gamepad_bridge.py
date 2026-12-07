"""Black-box tests for the rover_gamepad gamepad_bridge node.

The node is treated as a black box. Each test starts it with `ros2 run`, sends it JSON lines
over TCP (standing in for tools/windows_gamepad_sender.py) and checks what comes out: the Joy
messages it publishes, its log output and its exit code. Expected values come from the
package README, which is the specification.

Automated tests (no gamepad needed):
    python3 -m pytest src/rover_gamepad/test -v

Guided hardware check (real gamepad + Windows sender), skipped unless GAMEPAD=1:
    GAMEPAD=1 python3 -m pytest src/rover_gamepad/test -v -s -k hardware
"""

import json
import os
import signal
import socket
import subprocess
import threading
import time

import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from sensor_msgs.msg import Joy

NEUTRAL_AXES = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
NEUTRAL_BUTTONS = [0] * 11
TOL = 1e-4

READY_LOG = 'Waiting for windows_gamepad_sender.py'
MALFORMED_LOG = 'Ignoring malformed message'
FIELDS_LOG = 'Ignoring message with missing or invalid fields'
NO_CONTROLLER_LOG = 'Sender is running but no controller is connected on Windows'
DISCONNECTED_LOG = 'Windows sender disconnected'
SENDER_CONNECTED_LOG = 'Windows sender connected'
CONTROLLER_LOG = 'Controller connected'


# --------------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------------

def free_port():
    """Return a TCP port nothing is listening on, so tests never clash with a real session."""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def wait_for(condition, timeout=5.0, period=0.02):
    """Poll condition() until it is true or the timeout runs out. Returns the final result."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(period)
    return bool(condition())


def state(**fields):
    """A valid 'gamepad connected' message: everything neutral unless overridden."""
    msg = {'connected': True, 'buttons': 0, 'lt': 0, 'rt': 0,
           'lx': 0, 'ly': 0, 'rx': 0, 'ry': 0}
    msg.update(fields)
    return msg


def expected(axes=None, buttons=()):
    """Neutral output with some axes overridden ({index: value}) and some buttons pressed."""
    a = list(NEUTRAL_AXES)
    for index, value in (axes or {}).items():
        a[index] = value
    b = list(NEUTRAL_BUTTONS)
    for index in buttons:
        b[index] = 1
    return a, b


def assert_joy(msg, axes, buttons):
    assert list(msg.axes) == pytest.approx(axes, abs=TOL)
    assert list(msg.buttons) == buttons


def is_neutral(msg):
    return (list(msg.axes) == pytest.approx(NEUTRAL_AXES, abs=TOL)
            and list(msg.buttons) == NEUTRAL_BUTTONS)


def ros_env():
    """Make the node's log lines reach us immediately and without colour codes."""
    return dict(os.environ, PYTHONUNBUFFERED='1', RCUTILS_LOGGING_BUFFERED_STREAM='0',
                RCUTILS_COLORIZED_OUTPUT='0')


def bridge_command(port, topic, params):
    cmd = ['ros2', 'run', 'rover_gamepad', 'gamepad_bridge', '--ros-args',
           '-p', f'port:={port}', '-r', f'joy:={topic}']
    for name, value in params.items():
        cmd += ['-p', f'{name}:={value}']
    return cmd


def run_expecting_exit(port, params, timeout=15):
    """Start the node and wait for it to exit by itself. Returns (exit code, output)."""
    proc = subprocess.Popen(bridge_command(port, f'/test_joy_{port}', params),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=ros_env(), start_new_session=True)
    try:
        output, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        output, _ = proc.communicate()
        pytest.fail('node kept running instead of exiting:\n' + output)
    return proc.returncode, output


class Sender:
    """Stands in for windows_gamepad_sender.py: a TCP client that sends JSON lines."""

    def __init__(self, port):
        self.sock = socket.create_connection(('127.0.0.1', port), timeout=3)

    def send(self, msg):
        """Send a dict as one JSON line."""
        self.send_raw(json.dumps(msg).encode() + b'\n')

    def send_raw(self, data):
        self.sock.sendall(data)

    def close(self):
        self.sock.close()


class Listener:
    """A ROS node inside the test process that subscribes to whatever the bridge publishes."""

    def __init__(self):
        rclpy.init()
        self.node = rclpy.create_node('gamepad_bridge_tester')
        self.executor = SingleThreadedExecutor()
        self.executor.add_node(self.node)
        threading.Thread(target=self.executor.spin, daemon=True).start()

    def shutdown(self):
        self.executor.shutdown()
        self.node.destroy_node()
        rclpy.shutdown()


class Bridge:
    """One gamepad_bridge process, its captured log, and every Joy message it publishes."""

    def __init__(self, listener, port=None, params=None):
        self.port = port or free_port()
        self.topic = f'/test_joy_{self.port}'
        self.listener = listener
        self.log = []
        self.msgs = []
        self.times = []  # time.monotonic() at which each message arrived
        self.sub = listener.node.create_subscription(Joy, self.topic, self._on_joy, 10)
        self.proc = subprocess.Popen(bridge_command(self.port, self.topic, params or {}),
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, env=ros_env(), start_new_session=True)
        threading.Thread(target=self._read_output, daemon=True).start()

    def _read_output(self):
        for line in self.proc.stdout:
            self.log.append(line.rstrip())

    def _on_joy(self, msg):
        self.times.append(time.monotonic())
        self.msgs.append(msg)

    def log_count(self, text):
        return sum(text in line for line in self.log)

    def wait_ready(self):
        assert wait_for(lambda: self.log_count(READY_LOG) > 0, 15), \
            'node did not start:\n' + '\n'.join(self.log)
        assert wait_for(lambda: self.listener.node.count_publishers(self.topic) > 0, 10), \
            'test subscriber never saw the node publisher'
        time.sleep(0.3)  # let discovery settle in both directions
        return self

    def wait_msgs(self, n, timeout=3.0):
        """Wait until n messages have arrived and return the n-th."""
        assert wait_for(lambda: len(self.msgs) >= n, timeout), \
            f'expected {n} message(s), got {len(self.msgs)}'
        return self.msgs[n - 1]

    def interrupt(self):
        """Send SIGINT, the same as pressing Ctrl+C, and wait for the node to exit."""
        os.killpg(self.proc.pid, signal.SIGINT)
        self.proc.wait(timeout=10)

    def stop(self):
        if self.proc.poll() is None:
            try:
                self.interrupt()
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)
                self.proc.wait()
        if self.sub is not None:
            self.listener.node.destroy_subscription(self.sub)
            self.sub = None


@pytest.fixture(scope='module')
def listener():
    lst = Listener()
    yield lst
    lst.shutdown()


@pytest.fixture
def start_bridge(listener):
    """Start a fresh node for one test, with optional parameters as strings."""
    bridges = []

    def start(**params):
        bridge = Bridge(listener, params=params)
        bridges.append(bridge)
        return bridge.wait_ready()

    yield start
    for bridge in bridges:
        bridge.stop()


@pytest.fixture(scope='module')
def conv(listener):
    """One long-running node for the value tests. The long timeout stops neutral messages
    appearing between cases."""
    bridge = Bridge(listener, params={'timeout': '60.0'})
    try:
        bridge.wait_ready()
        bridge.sender = Sender(bridge.port)
        yield bridge
    finally:
        bridge.stop()


def convert(conv, msg):
    """Send one message and return the Joy message it produces."""
    n = len(conv.msgs) + 1
    conv.sender.send(msg)
    return conv.wait_msgs(n)


# --------------------------------------------------------------------------------------------
# README section 5: output values
# --------------------------------------------------------------------------------------------

CONVERSION_CASES = [
    # (raw input fields, expected axes {index: value}, expected pressed button indexes)
    # Worked examples table (section 5.3)
    ({}, {}, []),
    ({'ly': 32767}, {1: 1.0}, []),
    ({'ly': -32768}, {1: -1.0}, []),
    ({'ly': 16384}, {1: 0.4737}, []),
    ({'lx': -32768}, {0: 1.0}, []),
    ({'lx': 32767}, {0: -1.0}, []),
    ({'lx': 1000}, {0: 0.0}, []),
    ({'lx': 1638}, {0: 0.0}, []),
    ({'lx': 99999}, {0: -1.0}, []),
    ({'lt': 255}, {2: -1.0}, []),
    ({'lt': 128}, {2: -0.00392}, []),
    ({'lt': 999}, {2: -1.0}, []),
    ({'rt': -5}, {5: 1.0}, []),
    ({'buttons': 4096}, {}, [0]),
    ({'buttons': 4608}, {}, [0, 5]),
    ({'buttons': 4}, {6: 1.0}, []),
    ({'buttons': 12}, {6: 0.0}, []),
    ({'buttons': 3}, {7: 0.0}, []),
    # Same rules applied to the other stick, trigger and D-pad directions
    ({'rx': -32768}, {3: 1.0}, []),
    ({'rx': 32767}, {3: -1.0}, []),
    ({'ry': 32767}, {4: 1.0}, []),
    ({'ry': -32768}, {4: -1.0}, []),
    ({'rt': 255}, {5: -1.0}, []),
    ({'lt': -5}, {2: 1.0}, []),
    ({'buttons': 8}, {6: -1.0}, []),
    ({'buttons': 1}, {7: 1.0}, []),
    ({'buttons': 2}, {7: -1.0}, []),
    # Clamping both ways, decimal input, and no jump just past the deadzone edge
    ({'ly': 40000}, {1: 1.0}, []),
    ({'ly': -40000}, {1: -1.0}, []),
    ({'ly': 32767.0}, {1: 1.0}, []),
    ({'lx': -1966}, {0: 0.01053}, []),
    # Every bit set: Guide stays 0, D-pad opposites cancel
    ({'buttons': 65535}, {6: 0.0, 7: 0.0}, [0, 1, 2, 3, 4, 5, 6, 7, 9, 10]),
    # Bits with no button in the table are ignored
    ({'buttons': 0x0400 | 0x0800}, {}, []),
]


@pytest.mark.parametrize('fields, axes, buttons', CONVERSION_CASES,
                         ids=[str(case[0]) for case in CONVERSION_CASES])
def test_conversion(conv, fields, axes, buttons):
    assert_joy(convert(conv, state(**fields)), *expected(axes, buttons))


BUTTON_BITS = [
    (0x1000, 0, 'A'), (0x2000, 1, 'B'), (0x4000, 2, 'X'), (0x8000, 3, 'Y'),
    (0x0100, 4, 'LB'), (0x0200, 5, 'RB'), (0x0020, 6, 'Back'), (0x0010, 7, 'Start'),
    (0x0040, 9, 'L-stick click'), (0x0080, 10, 'R-stick click'),
]


@pytest.mark.parametrize('bit, index, name', BUTTON_BITS, ids=[b[2] for b in BUTTON_BITS])
def test_each_button(conv, bit, index, name):
    assert_joy(convert(conv, state(buttons=bit)), *expected(buttons=[index]))


def test_message_shape_and_header(conv):
    msg = convert(conv, state())
    assert len(msg.axes) == 8
    assert len(msg.buttons) == 11
    assert msg.header.frame_id == 'joy'
    assert msg.header.stamp.sec > 0


# --------------------------------------------------------------------------------------------
# README section 6: the TCP connection
# --------------------------------------------------------------------------------------------

def test_message_split_across_packets(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    data = json.dumps(state(ly=32767)).encode() + b'\n'
    sender.send_raw(data[:20])
    time.sleep(0.3)
    assert bridge.msgs == []
    sender.send_raw(data[20:])
    assert_joy(bridge.wait_msgs(1), *expected({1: 1.0}))
    time.sleep(0.3)
    assert len(bridge.msgs) == 1


def test_several_messages_in_one_packet_handled_in_order(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send_raw(b''.join(json.dumps(state(ly=v)).encode() + b'\n'
                             for v in (8192, 16384, 32767)))
    bridge.wait_msgs(3)
    time.sleep(0.3)
    assert len(bridge.msgs) == 3
    assert [m.axes[1] for m in bridge.msgs] == pytest.approx([0.2105, 0.4737, 1.0], abs=1e-3)


def test_trailing_carriage_return_tolerated(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send_raw(json.dumps(state(buttons=4096)).encode() + b'\r\n')
    assert_joy(bridge.wait_msgs(1), *expected(buttons=[0]))


MALFORMED = [b'not json', b'', b'[1, 2, 3]', b'5', b'"hi"', b'{"connected": tru']
INVALID_FIELDS = [
    ('only connected', json.dumps({'connected': True})),
    ('missing ry', json.dumps({k: v for k, v in state().items() if k != 'ry'})),
    ('string value', json.dumps(state(lx='100'))),
    ('bool value', json.dumps(state(lt=True))),
    ('null value', json.dumps(state(ly=None))),
    ('float buttons', json.dumps(state(buttons=4096.0))),
    ('NaN', json.dumps(state()).replace('"lx": 0', '"lx": NaN')),
    ('Infinity', json.dumps(state()).replace('"ly": 0', '"ly": Infinity')),
]
INVALID_CASES = (
    [pytest.param(line, MALFORMED_LOG, id=f'malformed {line!r}') for line in MALFORMED]
    + [pytest.param(line.encode(), FIELDS_LOG, id=name) for name, line in INVALID_FIELDS]
)


@pytest.mark.parametrize('line, warning', INVALID_CASES)
def test_invalid_message_ignored_with_warning(start_bridge, line, warning):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send_raw(line + b'\n')
    assert wait_for(lambda: bridge.log_count(warning) == 1)
    time.sleep(0.3)
    assert bridge.msgs == []
    assert bridge.proc.poll() is None, 'node stopped running'
    sender.send(state(buttons=4096))
    assert_joy(bridge.wait_msgs(1), *expected(buttons=[0]))


def test_partial_line_discarded_on_disconnect(start_bridge):
    bridge = start_bridge()
    sender = Sender(bridge.port)
    sender.send_raw(json.dumps(state(buttons=4096)).encode())  # no newline
    time.sleep(0.2)
    sender.close()
    assert wait_for(lambda: bridge.log_count(DISCONNECTED_LOG) == 1)
    time.sleep(0.3)
    assert bridge.msgs == []


def test_new_sender_accepted_after_disconnect(start_bridge):
    bridge = start_bridge(timeout='60.0')
    first = Sender(bridge.port)
    first.send(state(buttons=4096))
    bridge.wait_msgs(1)
    first.close()
    assert is_neutral(bridge.wait_msgs(2))
    second = Sender(bridge.port)
    second.send(state(buttons=8192))
    assert_joy(bridge.wait_msgs(3), *expected(buttons=[1]))
    assert wait_for(lambda: bridge.log_count(SENDER_CONNECTED_LOG) == 2)


def test_second_sender_waits_until_first_disconnects(start_bridge):
    bridge = start_bridge(timeout='60.0')
    first = Sender(bridge.port)
    first.send(state(buttons=4096))
    bridge.wait_msgs(1)
    second = Sender(bridge.port)
    second.send(state(buttons=8192))
    time.sleep(0.5)
    assert len(bridge.msgs) == 1, 'second sender was served while the first was connected'
    first.close()
    bridge.wait_msgs(3)
    assert is_neutral(bridge.msgs[1])
    assert_joy(bridge.msgs[2], *expected(buttons=[1]))


# --------------------------------------------------------------------------------------------
# README section 7: states and timing
# --------------------------------------------------------------------------------------------

def test_nothing_published_at_startup(start_bridge):
    bridge = start_bridge()
    time.sleep(1.5)
    assert bridge.msgs == []


def test_identical_messages_all_published(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    for _ in range(5):
        sender.send(state(ly=32767))
    bridge.wait_msgs(5)
    time.sleep(0.3)
    assert len(bridge.msgs) == 5
    for msg in bridge.msgs:
        assert_joy(msg, *expected({1: 1.0}))


@pytest.mark.parametrize('msg', [{'connected': False}, {'connected': None},
                                 {'connected': 0}, {}],
                         ids=['false', 'null', 'zero', 'missing'])
def test_not_connected_publishes_neutral_once(start_bridge, msg):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    for _ in range(3):
        sender.send(msg)
    assert is_neutral(bridge.wait_msgs(2))
    time.sleep(0.5)
    assert len(bridge.msgs) == 2
    assert wait_for(lambda: bridge.log_count(NO_CONTROLLER_LOG) == 1)


def test_sender_disconnect_publishes_neutral_once(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    sender.close()
    assert is_neutral(bridge.wait_msgs(2))
    assert wait_for(lambda: bridge.log_count(DISCONNECTED_LOG) == 1)
    time.sleep(0.5)
    assert len(bridge.msgs) == 2


def test_timeout_publishes_neutral_once(start_bridge):
    bridge = start_bridge()  # default timeout 0.5 s
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    assert is_neutral(bridge.wait_msgs(2, timeout=3))
    gap = bridge.times[1] - bridge.times[0]
    assert 0.45 <= gap <= 1.0, f'neutral arrived after {gap:.2f} s'
    assert wait_for(lambda: bridge.log_count('No controller data for 0.5s') == 1)
    time.sleep(1.0)
    assert len(bridge.msgs) == 2


def test_invalid_messages_do_not_count_as_data(start_bridge):
    bridge = start_bridge()  # default timeout 0.5 s
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    for _ in range(10):  # about 1 s of garbage, well past the timeout
        sender.send_raw(b'not json\n')
        time.sleep(0.1)
    assert len(bridge.msgs) == 2
    assert is_neutral(bridge.msgs[1])
    assert bridge.times[1] - bridge.times[0] <= 1.0


def test_valid_message_reactivates_after_neutral(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    sender.send({'connected': False})
    bridge.wait_msgs(2)
    sender.send(state(buttons=8192))
    assert_joy(bridge.wait_msgs(3), *expected(buttons=[1]))
    assert wait_for(lambda: bridge.log_count(CONTROLLER_LOG) == 2)


def test_ctrl_c_does_not_publish_neutral(start_bridge):
    bridge = start_bridge(timeout='60.0')
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    bridge.interrupt()
    time.sleep(0.5)
    assert len(bridge.msgs) == 1


# --------------------------------------------------------------------------------------------
# README section 4: parameters and startup
# --------------------------------------------------------------------------------------------

def test_startup_log(start_bridge):
    bridge = start_bridge()
    text = f'{READY_LOG} on 127.0.0.1:{bridge.port}, publishing on /joy'
    assert bridge.log_count(text) == 1


@pytest.mark.parametrize('params, message', [
    ({'deadzone': '1.0'}, 'deadzone must be >= 0 and < 1, got 1.0'),
    ({'deadzone': '-0.1'}, 'deadzone must be >= 0 and < 1, got -0.1'),
    ({'timeout': '0.0'}, 'timeout must be > 0, got 0.0'),
    ({'timeout': '-1.0'}, 'timeout must be > 0, got -1.0'),
])
def test_invalid_parameter_exits_with_error(params, message):
    code, output = run_expecting_exit(free_port(), params)
    assert code != 0
    assert message in output


def test_port_already_in_use_exits_with_error():
    port = free_port()
    with socket.socket() as blocker:
        blocker.bind(('127.0.0.1', port))
        blocker.listen(1)
        code, output = run_expecting_exit(port, {})
    assert code != 0
    assert 'Address already in use' in output


def test_zero_deadzone(start_bridge):
    bridge = start_bridge(deadzone='0.0', timeout='60.0')
    Sender(bridge.port).send(state(lx=-1000))
    assert bridge.wait_msgs(1).axes[0] == pytest.approx(1000 / 32767, abs=TOL)


def test_whole_number_deadzone_accepted(start_bridge):
    """README says 0 is a valid deadzone; people will naturally type 0 rather than 0.0."""
    bridge = start_bridge(deadzone='0', timeout='60.0')
    Sender(bridge.port).send(state(lx=-1000))
    assert bridge.wait_msgs(1).axes[0] == pytest.approx(1000 / 32767, abs=TOL)


def test_custom_deadzone(start_bridge):
    bridge = start_bridge(deadzone='0.2', timeout='60.0')
    Sender(bridge.port).send(state(lx=-3277, ly=19660))  # lx ~0.1 (inside), ly ~0.6
    msg = bridge.wait_msgs(1)
    assert msg.axes[0] == pytest.approx(0.0, abs=TOL)
    assert msg.axes[1] == pytest.approx(0.5, abs=1e-3)  # (0.6 - 0.2) / (1 - 0.2)


def test_custom_timeout(start_bridge):
    bridge = start_bridge(timeout='1.5')
    sender = Sender(bridge.port)
    sender.send(state(buttons=4096))
    bridge.wait_msgs(1)
    assert is_neutral(bridge.wait_msgs(2, timeout=4))
    gap = bridge.times[1] - bridge.times[0]
    assert 1.45 <= gap <= 2.0, f'neutral arrived after {gap:.2f} s'


# --------------------------------------------------------------------------------------------
# Guided hardware check: real gamepad + windows_gamepad_sender.py (run with GAMEPAD=1 and -s)
# --------------------------------------------------------------------------------------------

def only_button(index):
    return lambda m: list(m.buttons) == [int(i == index) for i in range(11)]


HARDWARE_STEPS = [
    ('Press and hold A', only_button(0)),
    ('Press and hold B', only_button(1)),
    ('Press and hold X', only_button(2)),
    ('Press and hold Y', only_button(3)),
    ('Press and hold LB (left bumper)', only_button(4)),
    ('Press and hold RB (right bumper)', only_button(5)),
    ('Press and hold Back', only_button(6)),
    ('Press and hold Start', only_button(7)),
    ('Click the LEFT stick down and hold', only_button(9)),
    ('Click the RIGHT stick down and hold', only_button(10)),
    ('Push the LEFT stick fully UP', lambda m: m.axes[1] > 0.9),
    ('Push the LEFT stick fully DOWN', lambda m: m.axes[1] < -0.9),
    ('Push the LEFT stick fully LEFT', lambda m: m.axes[0] > 0.9),
    ('Push the LEFT stick fully RIGHT', lambda m: m.axes[0] < -0.9),
    ('Push the RIGHT stick fully UP', lambda m: m.axes[4] > 0.9),
    ('Push the RIGHT stick fully DOWN', lambda m: m.axes[4] < -0.9),
    ('Push the RIGHT stick fully LEFT', lambda m: m.axes[3] > 0.9),
    ('Push the RIGHT stick fully RIGHT', lambda m: m.axes[3] < -0.9),
    ('Pull LT fully', lambda m: m.axes[2] < -0.9),
    ('Pull RT fully', lambda m: m.axes[5] < -0.9),
    ('Press D-pad UP', lambda m: m.axes[7] == 1.0),
    ('Press D-pad DOWN', lambda m: m.axes[7] == -1.0),
    ('Press D-pad LEFT', lambda m: m.axes[6] == 1.0),
    ('Press D-pad RIGHT', lambda m: m.axes[6] == -1.0),
]


def released(m):
    """Nothing pressed. Sticks allowed a little drift."""
    return (list(m.buttons) == NEUTRAL_BUTTONS
            and all(abs(m.axes[i]) < 0.1 for i in (0, 1, 3, 4, 6, 7))
            and m.axes[2] > 0.9 and m.axes[5] > 0.9)


def hardware_step(bridge, instruction, check, timeout=15):
    print(f'\n>>> {instruction}  ({timeout} s)', flush=True)
    start = len(bridge.msgs)
    ok = wait_for(lambda: any(check(m) for m in bridge.msgs[start:]), timeout)
    print('    OK' if ok else '    FAILED', flush=True)
    return ok

@pytest.mark.manual
@pytest.mark.skipif(os.environ.get('GAMEPAD') != '1',
                    reason='needs a real gamepad: set GAMEPAD=1 and run the Windows sender')
def test_hardware_guided(listener):
    bridge = Bridge(listener, port=5005)  # the Windows sender's default port
    failures = []
    try:
        bridge.wait_ready()
        print('\nStart windows_gamepad_sender.py in PowerShell now (or leave it running).',
              flush=True)
        if not wait_for(lambda: bridge.log_count(CONTROLLER_LOG) > 0, 60):
            pytest.skip('no gamepad data within 60 s: is windows_gamepad_sender.py running '
                        'with the gamepad plugged in?')

        for instruction, check in HARDWARE_STEPS:
            if not hardware_step(bridge, instruction, check):
                failures.append(instruction)
            hardware_step(bridge, 'Let go of everything', released, timeout=10)

        print('\n>>> Unplug the gamepad USB cable  (20 s)', flush=True)
        before = bridge.log_count(NO_CONTROLLER_LOG)
        ok = wait_for(lambda: bridge.log_count(NO_CONTROLLER_LOG) > before
                      and is_neutral(bridge.msgs[-1]), 20)
        print('    OK' if ok else '    FAILED', flush=True)
        if not ok:
            failures.append('Unplug gives the neutral message and a warning')

        if not hardware_step(bridge, 'Plug it back in, then press and hold A',
                             only_button(0), timeout=30):
            failures.append('Replug and press A')
    finally:
        bridge.stop()
    assert not failures, 'failed steps: ' + '; '.join(failures)