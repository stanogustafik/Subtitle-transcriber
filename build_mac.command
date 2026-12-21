#!/bin/bash
# Builds "dist/Subtitle Transcriber.app" (double-click on a Mac with Python 3.10+)
cd "$(dirname "$0")" || exit 1
python3 -m pip install -r requirements.txt pyinstaller && python3 build.py
read -r -p "Press Enter to close…"
