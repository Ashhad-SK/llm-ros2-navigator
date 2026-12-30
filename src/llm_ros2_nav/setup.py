from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'llm_ros2_nav'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
    ],
    install_requires=['setuptools', 'PyYAML'],
    zip_safe=True,
    maintainer='Ashhad SK',
    maintainer_email='ashhadsk599@gmail.com',
    description='Natural-language navigation for ROS 2 and Nav2.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'llm_navigator_node = llm_ros2_nav.nav_node:main',
            'nl_cli = llm_ros2_nav.cli:main',
        ],
    },
)
