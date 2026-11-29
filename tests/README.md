# tests

Runs every registered test in the repo with one command and writes the results to `results.csv`.

The test files stay in their own packages (`src/<package>/test/`). This folder only lists and runs them.

## Files

| File | Purpose |
|---|---|
| `run_all_tests.py` | The runner. Runs every file in `test_registry.csv`, one after another. |
| `test_registry.csv` | The list of test files to run, the nodes they test, and what their manual tests need. |
| `results.csv` | Created by the runner and overwritten each run. One row per test. Not committed (see `.gitignore`). |

## Automatic and manual tests

- **Automatic:** needs no hardware and no person. Runs anywhere.
- **Manual:** needs physical hardware attached (camera, gamepad) and/or a person (pressing buttons, unplugging a cable). These are marked in the test files with `@pytest.mark.manual`.

## Running

From the repo root in WSL, after building and sourcing:

```bash
colcon build --symlink-install
source install/setup.bash

python3 tests/run_all_tests.py            # automatic tests only (default)
python3 tests/run_all_tests.py --manual   # manual tests only, follow the on-screen prompts
python3 tests/run_all_tests.py --all      # both
```

- Every file runs to the end even if a test fails. A summary and the list of failures are printed at the end.
- The exit code is 0 if nothing failed, 1 otherwise.
- In automatic mode, manual tests are listed in `results.csv` as `skipped`.
- Manual tests whose hardware isn't attached are reported as `skipped`, not `failed`.

## results.csv

| Column | Meaning |
|---|---|
| `run_started` | When the run started |
| `package` | Package the test belongs to |
| `test_file` | Path of the test file |
| `test_name` | Name of the test |
| `type` | `automatic` or `manual` |
| `result` | `passed`, `failed`, `skipped` or `error` |
| `duration_s` | Time the test took, in seconds |
| `message` | Reason for a failure or skip, empty if passed |

It's ignored by git so it isn't committed by accident. To share a run on purpose:

```bash
git add -f tests/results.csv
```

## Adding a new test file

1. Write the pytest file in the package's `test/` folder. Tests should start the nodes they need.
2. Mark any test that needs hardware or a person with `@pytest.mark.manual`.
3. Add a row to `test_registry.csv`. Put any environment variables the manual tests need in `manual_env`, separated by spaces (e.g. `GAMEPAD=1 OTHER=1`).