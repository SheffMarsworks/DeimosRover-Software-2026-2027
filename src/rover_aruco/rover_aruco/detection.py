"""
ArUco marker detection and drawing with plain OpenCV (no ROS).

Works with the OpenCV 4.5, comes with ROS 2 Humble and with
OpenCV 4.7+, which changed how the ArUco functions are called.
"""

from typing import List, NamedTuple

import cv2
import numpy as np

# Marker set used in the ARC RSCP example (aruco_detection_example.py)
DEFAULT_DICTIONARY = 'DICT_ARUCO_ORIGINAL'

GREEN = (0, 255, 0)
RED = (0, 0, 255)
BLUE = (255, 0, 0)
YELLOW = (0, 255, 255)
BLACK = (0, 0, 0)
FONT = cv2.FONT_HERSHEY_SIMPLEX


class Marker(NamedTuple):
    """One marker found in an image."""

    id: int
    # 4x2 array of pixel corners, in order top-left, top-right,
    # bottom-right, bottom-left (as printed on the marker)
    corners: np.ndarray

    @property
    def center(self):
        """Pixel (x, y) at the middle of the marker."""
        x, y = self.corners.mean(axis=0)
        return int(x), int(y)


def get_dictionary(name):
    """Return the predefined ArUco dictionary called name, e.g. DICT_4X4_50."""
    if not name.startswith('DICT_') or not hasattr(cv2.aruco, name):
        raise ValueError(f'Unknown ArUco dictionary: {name}')
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, name))


class MarkerDetector:
    """Finds markers from one ArUco dictionary in images."""

    def __init__(self, dictionary_name=DEFAULT_DICTIONARY):
        dictionary = get_dictionary(dictionary_name)
        if hasattr(cv2.aruco, 'ArucoDetector'):
            # OpenCV 4.7+
            detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
            self._detect = detector.detectMarkers
        else:
            # OpenCV 4.5 / 4.6 (ROS 2 Humble on Ubuntu 22.04)
            parameters = cv2.aruco.DetectorParameters_create()
            self._detect = lambda gray: cv2.aruco.detectMarkers(
                gray, dictionary, parameters=parameters)

    def detect(self, image) -> List[Marker]:
        """Return the markers in a BGR or greyscale image, sorted by ID."""
        gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        corners, ids, _rejected = self._detect(gray)
        if ids is None:
            return []
        markers = [Marker(int(i), c.reshape(4, 2)) for i, c in zip(ids.flatten(), corners)]
        return sorted(markers, key=lambda m: m.id)


def _put_label(image, text, x, y, scale=0.7):
    """Write text with a black box behind it so it is readable on any background."""
    (w, h), baseline = cv2.getTextSize(text, FONT, scale, 2)
    x = min(max(x, 0), max(image.shape[1] - w, 0))
    y = min(max(y, h + 4), image.shape[0] - baseline)
    cv2.rectangle(image, (x - 2, y - h - 4), (x + w + 2, y + baseline), BLACK, -1)
    cv2.putText(image, text, (x, y), FONT, scale, YELLOW, 2, cv2.LINE_AA)


def draw_markers(image, markers):
    """
    Return a copy of image with each marker outlined and labelled with its ID.

    Green outline, red dot on the marker's top-left corner (shows which way
    up it is), blue dots on the other corners, and a summary line at the top.
    """
    out = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image.copy()
    for marker in markers:
        points = marker.corners.astype(np.int32)
        cv2.polylines(out, [points], True, GREEN, 2)
        for i, (x, y) in enumerate(points):
            cv2.circle(out, (int(x), int(y)), 5, RED if i == 0 else BLUE, -1)
        _put_label(out, f'ID {marker.id}',
                   int(points[:, 0].min()), int(points[:, 1].min()) - 10)
    if markers:
        summary = 'Markers: ' + ', '.join(str(m.id) for m in markers)
    else:
        summary = 'No markers'
    _put_label(out, summary, 10, 30)
    return out


def generate_marker(marker_id, size=400, dictionary_name=DEFAULT_DICTIONARY):
    """
    Return a greyscale image of one marker with a white border around it.

    The white border matters: the detector can't find a marker whose
    black edge touches the edge of the image or something dark.
    """
    dictionary = get_dictionary(dictionary_name)
    if hasattr(cv2.aruco, 'generateImageMarker'):
        marker = cv2.aruco.generateImageMarker(dictionary, marker_id, size)  # OpenCV 4.7+
    else:
        marker = cv2.aruco.drawMarker(dictionary, marker_id, size)
    border = size // 4
    return cv2.copyMakeBorder(marker, border, border, border, border,
                              cv2.BORDER_CONSTANT, value=255)
