from setuptools import setup

setup(
    name='clienter-tas',
    version='4.4',
    description='Tool-Assisted Speedrun Input Recorder, Executor, Timeline, Macros & Storage CLI',
    long_description=open('README.md', encoding='utf-8').read(),
    long_description_content_type='text/markdown',
    py_modules=['ctas'],
    entry_points={
        'console_scripts': [
            'cTas=ctas:main',
            'ctas=ctas:main',
        ],
    },
    python_requires='>=3.8',
    classifiers=[
        'Development Status :: 4 - Beta',
        'Environment :: Console',
        'Intended Audience :: Developers',
        'License :: OSI Approved :: MIT License',
        'Operating System :: OS Independent',
        'Programming Language :: Python :: 3',
        'Topic :: Games/Entertainment',
        'Topic :: Utilities',
    ],
)
