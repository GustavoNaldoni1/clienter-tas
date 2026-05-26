# setup.py
from setuptools import setup

setup(
    name='clienter-tas',
    version='4.0',
    description='Tool-Assisted Speedrun CLI',
    py_modules=['ctas'],
    entry_points={
        'console_scripts': [
            'cTas=ctas:main',
            'ctas=ctas:main',
        ],
    },
    python_requires='>=3.6',
)
