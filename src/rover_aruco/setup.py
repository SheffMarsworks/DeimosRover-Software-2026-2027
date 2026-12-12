import os

from setuptools import find_packages, setup

package_name = 'rover_aruco'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        (os.path.join('share', package_name), ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='adam',
    maintainer_email='adam.mohamed.shafik@gmail.com',
    description='Detects ArUco markers in the camera feed and prints their IDs.',
    license='MIT',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'aruco_detector = rover_aruco.aruco_detector:main',
            'generate_marker = rover_aruco.generate_marker:main',
        ],
    },
)
