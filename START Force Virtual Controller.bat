@echo off
rem Force Virtual Controller 1.0.2 - starts the controller from this folder (needs Python).
rem Each package is installed on its own and only from ready-made wheels, so one that has no wheel for
rem this Python (lz4 on Python 3.15) is skipped instead of stopping the others. Without lz4 the screen
rem picture is just slower.
cd /d "%~dp0"
python -c "import PIL" 2>nul || python -m pip install --quiet --only-binary=:all: pillow
python -c "import zstandard" 2>nul || python -m pip install --quiet --only-binary=:all: zstandard
python -c "import lz4.block" 2>nul || python -m pip install --quiet --only-binary=:all: lz4 || echo lz4 skipped: the screen picture will be slower.
start "" pythonw force_launcher.py
