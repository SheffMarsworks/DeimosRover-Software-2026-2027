# Overview

One command, `python3 tests/run_all_tests.py`, runs every registered test in the DeimosRover-Software-2026-2027 repo, one file after another, and writes a pass/fail report to `tests/results.csv`.

Before this, each package's tests had to be run by hand with their own pytest command. The tests/ folder at the repo root now holds:
• a registry (`test_registry.csv`) listing every test file to run
• a runner (`run_all_tests.py`) that runs them all and keeps going after failures
• a results file (`results.csv`) with one row per test, overwritten on every run

The test files themselves stay inside their own ROS packages (`src/<package>/test/`). The runner only points at them.

Tests are split into two types. Automatic tests need no hardware and no person, so they run on any laptop. Manual tests need real hardware (camera, gamepad) and/or a person to press buttons or unplug cables. When hardware is missing, those tests show as `skipped`, not `failed`.

# Folder Layout

The runner and its lists live in `tests/`; the test code lives in each package's own `test/` folder.

DeimosRover-Software-2026-2027/
├── src/
│   ├── rover_camera/
│   │   └── test/test_camera_feed_blackbox.py   ← camera tests
│   └── rover_gamepad/
│       └── test/test_gamepad_bridge.py         ← gamepad tests
└── tests/                                      ← the test system
    ├── README.md
    ├── run_all_tests.py
    ├── test_registry.csv
    ├── .gitignore
    └── results.csv                             ← created by each run,

# Guidance

Anyone who wants to add new nodes/tests only has to edit the `test_registry.csv` 
where there's one row per test file: which package, which file, which nodes it tests, what its manual tests need

# Key information

This works as Black-Box testing. Each test starts the node as a separate process with `ros2 run`, gives it inputs, and checks what it publishes, logs and returns. Nothing needs to be running before a test starts.

Automatic vs manual: A test is manual if it is marked `@pytest.mark.manual` in its test file. Every other test is automatic.

`Automatic` needs no hardware or person. Gamepad tests that send fake JSON over TCP; camera tests with no camera. Default mode, `--all`

`Manual` Real hardware and/or a person required. Live camera feed; pressing every gamepad button; unplugging the camera. Runs in `--manual`, `--all`


`Results` Every test ends as one of four results in `results.csv`:

`passed` | The node did what its README says
`failed` | The node did something different from its README
`skipped` | Not run: a manual test in automatic mode, or its hardware isn't attached
`error` | The test itself couldn't run: file missing, package not built, import failed, crash in setup or teardown


# Running

Before you run build and source the workspace in the terminal you will run from; the runner refuses to start otherwise.

```bash
cd ~/marsworks/DeimosRover-Software-2026-2027
git pull origin main
colcon build --symlink-install
source install/setup.bash
```

Stop any node you started by hand (camera_feed, gamepad_bridge, rqt_image_view) before a run. They can hold the camera or the gamepad port.

Use automatic mode for everyday checks, and manual mode only when the hardware and a person are there.

Scenario | Command | What you get

Everyday check on a laptop, no hardware | `python3 tests/run_all_tests.py` | All automatic tests run; manual ones listed as skipped

Hardware on the bench, a person present | `python3 tests/run_all_tests.py --manual` | Only manual tests; follow the on-screen prompts

Full check before a demo or competition | `python3 tests/run_all_tests.py --all` | Everything

Manual mode, no hardware attached | `python3 tests/run_all_tests.py --manual` | All manual tests skipped; the gamepad one waits 60 s first

Help | `python3 tests/run_all_tests.py --help` | The three options


# Reading the Results

The summary at the end of the terminal output tells you whether anything is wrong; `results.csv` tells you which test and why.

`results.csv` columns

Column | Meaning
run_started | Date and time the run started (same on every row)
package | Package the test belongs to
test_file | Path of the test file
test_name | Test name; (whole file) when the file couldn't run at all
type | automatic or manual
result | passed, failed, skipped or error
duration_s | Seconds the test took
message | Reason for a failure or skip; empty if passed


# Sharing Test Results

`results.csv` is overwritten every run and ignored by git, so it is never committed by accident. To share one run on purpose:

```bash
git add -f tests/results.csv
git commit -m "Test results from <date>, <what was attached>"
```


# Hardware Setup

The hardware setup guide is/should be present in each nodes read.me that is being tested so hardware setup should be done from there

Also because it is different on our devices vs how it will be on the actual rover so once we start wiring up the physical rover I will update this accordingly.


# Adding tests for a new node

Write a pytest file in the package's `test/` folder, mark its hardware tests `manual`, and add one row to the registry. The runner needs no changes.
1.  Make sure the node has a README that says what goes in and what comes out: topics, message types, parameters, edge cases. Black-box tests are written against it.
2.  Create the test file in `src/<package>/test/`, named `test_<something>.py` so pytest finds it.
3.  Write the tests so they start their own node, e.g. with `subprocess.Popen(['ros2', 'run', '<package>', '<executable>', '--ros-args', ...])`, and stop it at the end. Use a unique topic or port per test (remap with `-r`) so tests never clash with each other or a real session.
4.  Mark every test that needs hardware or a person:

```bash
@pytest.mark.manual
@pytest.mark.skipif(not os.path.exists('/dev/ttyUSB0'), reason='motor board not connected')
def test_motor_spins():
    ...
```
The `skipif` makes a missing device show as `skipped`. Put the hardware check first, so the test never waits or fails just because the hardware is absent.
5.  If a manual test needs a person, keep it switched off unless an environment variable is set (like `GAMEPAD=1`), and print clear prompts with `print(..., flush=True)`.
6.  Add a row to `tests/test_registry.csv`
7.  Build, source and run: `colcon build --symlink-install, source install/setup.bash, python3 tests/run_all_tests.py`. Your tests should appear in the summary and in `results.csv`.


# Registry Columns

Column | What to put
package | ROS package name, exactly as built
test_file | Path from the repo root
nodes_tested | Node(s) the file starts and tests
manual_needs | Hardware and people the manual tests need; quote it if it contains a comma
manual_env | Variables set in `--manual` / `--all` mode, space-separated; empty if none
description | One line

To turn a file off for a while, start its row with `#`. The runner skips rows whose `package` starts with `#`


# Things to Avoid
1. Do not move test files into tests/. Keep them in their packages.
2. Do not make a test depend on another test having run first. The runner order is the registry order, but each test should stand alone.
3. Do not hard-code /joy, /camera/image_raw or port 5005 in automatic tests. A real session on that topic or port would interfere.


# Current Tests

Package | Node | Test file | Automatic | Manual

rover_camera | camera_feed | test_camera_feed_blackbox.py | 10 | 14
rover_gamepad | gamepad_bridge | test_gamepad_bridge.py | 85 | 1
