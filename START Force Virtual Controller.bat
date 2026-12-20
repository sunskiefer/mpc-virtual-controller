@echo off
rem Force Virtual Controller 0.1.24 - starts the controller from this folder (needs Python, as before).
cd /d "%~dp0"
python -c "import PIL, zstandard, lz4.block" 2>nul || python -m pip install --quiet pillow zstandard lz4
start "" pythonw force_launcher.py
