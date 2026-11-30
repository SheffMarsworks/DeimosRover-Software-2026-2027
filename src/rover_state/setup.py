import os

from setuptools import find_packages, setup

package_name = 'rover_state'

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
    description='Publishes the rover mission and control mode on /rover/state.',
    license='MIT',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'state_publisher = rover_state.state_publisher:main',
            'state_picker = rover_state.state_picker:main',
        ],
    },
)
