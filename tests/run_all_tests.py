#!/usr/bin/env python3
"""Run every test file listed in tests/test_registry.csv and write tests/results.csv.

Run in WSL after building and sourcing the workspace:
    python3 tests/run_all_tests.py            # automatic tests only (default)
    python3 tests/run_all_tests.py --manual   # manual tests only (hardware and/or a person)
    python3 tests/run_all_tests.py --all      # both

A test is manual if it is marked @pytest.mark.manual; every other test is automatic.
Every file runs to the end, then a summary is printed.
Exit code: 0 if nothing failed, 1 if any test failed or errored, 2 if the runner could not
start, 130 if interrupted with Ctrl+C.
"""

import argparse
import csv
from datetime import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(TESTS_DIR)
REGISTRY = os.path.join(TESTS_DIR, 'test_registry.csv')
RESULTS = os.path.join(TESTS_DIR, 'results.csv')

COLUMNS = ['run_started', 'package', 'test_file', 'test_name', 'type', 'result',
           'duration_s', 'message']
RESULT_ORDER = ['passed', 'skipped', 'failed', 'error']  # from best to worst
WHOLE_FILE = '(whole file)'
MARKER_HELP = 'manual: needs physical hardware and/or a person'
MANUAL_SKIP_MESSAGE = 'manual test: run with --manual or --all'


def parse_args():
    parser = argparse.ArgumentParser(
        description='Run all tests listed in tests/test_registry.csv.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--manual', action='store_true',
                      help='run only manual tests (hardware and/or a person needed)')
    mode.add_argument('--all', action='store_true', help='run automatic and manual tests')
    args = parser.parse_args()
    if args.manual:
        return 'manual'
    if args.all:
        return 'all'
    return 'automatic'


def short(text, limit=300):
    """First non-empty line of text, trimmed to a readable length."""
    for line in (text or '').splitlines():
        line = ' '.join(line.split())
        if line:
            return line if len(line) <= limit else line[:limit - 3] + '...'
    return ''


def read_registry():
    """Return the registry rows, skipping blank rows and rows starting with #."""
    with open(REGISTRY, newline='') as f:
        rows = []
        for row in csv.DictReader(f):
            row = {key: (value or '').strip() for key, value in row.items() if key}
            if row.get('package') and not row['package'].startswith('#'):
                rows.append(row)
    return rows


def parse_env(text):
    """'GAMEPAD=1 OTHER=2' -> {'GAMEPAD': '1', 'OTHER': '2'}"""
    env = {}
    for item in text.split():
        key, sep, value = item.partition('=')
        if sep and key:
            env[key] = value
    return env


def package_is_sourced(package):
    for prefix in os.environ.get('AMENT_PREFIX_PATH', '').split(os.pathsep):
        if prefix and os.path.isdir(os.path.join(prefix, 'share', package)):
            return True
    return False


def pytest_command(test_file, extra):
    return [sys.executable, '-m', 'pytest', test_file,
            '-p', 'no:cacheprovider',        # don't leave .pytest_cache folders behind
            '-o', f'markers={MARKER_HELP}',  # register the manual marker
            *extra]


def collect_manual(test_file):
    """Return (names of the tests marked manual, error text). Names is None on failure."""
    proc = subprocess.run(pytest_command(test_file, ['--collect-only', '-q', '-m', 'manual']),
                          cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode not in (0, 5):  # 5 = no tests matched, which is fine
        output = proc.stdout + proc.stderr
        lines = output.strip().splitlines()
        errors = [line for line in lines if line.startswith('E ')]
        return None, short(errors[0][1:] if errors else (lines[-1] if lines else 'unknown error'))
    names = [line.strip().split('::')[-1] for line in proc.stdout.splitlines() if '::' in line]
    return names, ''


def parse_junit(path):
    """Return {test name: (result, duration, message)} from a pytest JUnit XML file."""
    results = {}
    tags = {'failure': 'failed', 'error': 'error', 'skipped': 'skipped'}
    for case in ET.parse(path).getroot().iter('testcase'):
        name = case.get('name')
        duration = float(case.get('time') or 0)
        result, message = 'passed', ''
        for child in case:
            outcome = tags.get(child.tag)
            if outcome and RESULT_ORDER.index(outcome) > RESULT_ORDER.index(result):
                result = outcome
                message = short(child.get('message') or child.text)
        old = results.get(name)
        if old is None or RESULT_ORDER.index(result) > RESULT_ORDER.index(old[0]):
            results[name] = (result, duration, message)
    return results


def run_file(test_file, mode, manual_env):
    """Run one test file with pytest. Return (results or None, pytest exit code)."""
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = os.path.join(tmp, 'results.xml')
        extra = ['-v', '-rfEs', f'--junitxml={xml_path}']
        env = dict(os.environ)
        if mode == 'automatic':
            extra += ['-m', 'not manual']
        else:
            extra += ['-s']  # show the on-screen prompts of manual tests
            env.update(manual_env)
            if mode == 'manual':
                extra += ['-m', 'manual']
        code = subprocess.run(pytest_command(test_file, extra), cwd=REPO_ROOT, env=env).returncode
        if not os.path.exists(xml_path):
            return None, code
        return parse_junit(xml_path), code


def run_entry(entry, mode, started):
    """Run one registry row and return its rows for results.csv."""
    package, test_file = entry['package'], entry['test_file']

    def row(name, kind, result, duration, message):
        return {'run_started': started, 'package': package, 'test_file': test_file,
                'test_name': name, 'type': kind, 'result': result,
                'duration_s': f'{duration:.2f}', 'message': message}

    print(f'\n=== {package}: {test_file} ({mode}) ===', flush=True)
    if not os.path.isfile(os.path.join(REPO_ROOT, test_file)):
        print('Test file not found.')
        return [row(WHOLE_FILE, '', 'error', 0, 'test file not found')]
    if not package_is_sourced(package):
        print(f'Package {package} not found.')
        return [row(WHOLE_FILE, '', 'error', 0,
                    f'package {package} not found: build it and source install/setup.bash')]

    manual, problem = collect_manual(test_file)
    if manual is None:
        print(f'Could not collect tests: {problem}')
        return [row(WHOLE_FILE, '', 'error', 0, f'could not collect tests: {problem}')]
    if mode == 'manual' and not manual:
        print('No manual tests in this file.')
        return []

    results, code = run_file(test_file, mode, parse_env(entry.get('manual_env', '')))
    if results is None:
        return [row(WHOLE_FILE, '', 'error', 0, f'pytest exited with code {code} '
                    'and wrote no results')]

    rows = [row(name, 'manual' if name in manual else 'automatic', *values)
            for name, values in results.items()]
    if mode == 'automatic':
        rows += [row(name, 'manual', 'skipped', 0, MANUAL_SKIP_MESSAGE) for name in manual]
    return rows


def write_results(rows):
    with open(RESULTS, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def summarise(rows, interrupted):
    counts = {result: 0 for result in RESULT_ORDER}
    for r in rows:
        counts[r['result']] += 1
    bad = [r for r in rows if r['result'] in ('failed', 'error')]

    print('\n' + '=' * 78)
    if interrupted:
        print('INTERRUPTED: results are incomplete.')
    print(f"Summary: {counts['passed']} passed, {counts['failed']} failed, "
          f"{counts['error']} errors, {counts['skipped']} skipped")
    if bad:
        print('\nFailures:')
        for r in bad:
            print(f"  [{r['result']}] {r['package']} :: {r['test_name']}")
            if r['message']:
                print(f"      {r['message']}")
    print(f'\nResults written to {os.path.relpath(RESULTS)}')
    if interrupted:
        return 130
    return 1 if bad else 0


def main():
    mode = parse_args()
    if shutil.which('ros2') is None or not os.environ.get('AMENT_PREFIX_PATH'):
        print('ROS 2 is not sourced. From the repo root, run:\n'
              '    source install/setup.bash\n'
              'and then run this script again.')
        return 2

    registry = read_registry()
    started = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f'Running {mode} tests from {len(registry)} registered file(s).')

    rows, interrupted = [], False
    try:
        for entry in registry:
            rows += run_entry(entry, mode, started)
    except KeyboardInterrupt:
        interrupted = True

    write_results(rows)
    return summarise(rows, interrupted)


if __name__ == '__main__':
    sys.exit(main())