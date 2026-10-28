#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3.12 scripts/pm.py doctor
python3.12 scripts/validate_assets.py
python3.12 -m unittest discover -s tests -v
