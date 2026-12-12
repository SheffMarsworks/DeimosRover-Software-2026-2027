"""
Save ArUco marker images to print or show on a phone for testing.

Example: ros2 run rover_aruco generate_marker 0 7 23
"""

import argparse
import os
import sys

import cv2

from rover_aruco.detection import DEFAULT_DICTIONARY, generate_marker


def main(args=None):
    parser = argparse.ArgumentParser(
        description='Save ArUco marker images (PNG) for testing the detector.')
    parser.add_argument('ids', type=int, nargs='+', help='marker IDs to make')
    parser.add_argument('--size', type=int, default=400,
                        help='marker size in pixels, not counting the white border '
                             '(default 400)')
    parser.add_argument('--dictionary', default=DEFAULT_DICTIONARY,
                        help=f'ArUco dictionary (default {DEFAULT_DICTIONARY})')
    parser.add_argument('--out', default='.', help='folder to save to (default: here)')
    options = parser.parse_args(args)

    os.makedirs(options.out, exist_ok=True)
    for marker_id in options.ids:
        try:
            image = generate_marker(marker_id, options.size, options.dictionary)
        except (ValueError, cv2.error) as e:
            print(f'Could not make marker {marker_id}: {e}', file=sys.stderr)
            return 1
        path = os.path.join(options.out, f'marker_{marker_id}.png')
        cv2.imwrite(path, image)
        print(f'Saved {path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
