import os
from glob import glob
from setuptools import find_packages, setup

package_name = 'rover_lidar'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        (os.path.join('share', package_name), ['package.xml']),
        (os.path.join('share', package_name, 'config'),
            glob('config/*.yaml') + glob('config/*.json')),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='yankikirlikova05',
    maintainer_email='yankikirlikova05@users.noreply.github.com',
    description='Publishes the Livox Mid-360 LiDAR feed on /lidar/points.',
    license='MIT',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'lidar_feed = rover_lidar.lidar_feed:main',
        ],
    },
)
