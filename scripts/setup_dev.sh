#!/usr/bin/env bash
# Dev / CI setup (x86_64 or aarch64, NO hardware, NO ROS).
#
# Creates a plain venv and installs the simulator + dev extras, then runs the
# no-hardware test suite. This is the surface for developing/testing the research logic
# without the Kinova arm, the RealSense camera, or ROS.
#
# Env overrides: FD_VENV (default .venv), FD_PYTHON (default python3).
set -euo pipefail
cd "$(dirname "$0")/.."

VENV="${FD_VENV:-.venv}"
PYTHON="${FD_PYTHON:-python3}"

echo ">> Creating dev venv: $VENV"
"$PYTHON" -m venv "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -U pip

echo ">> Installing feeding_deployment[sim,dev]"
pip install -e ".[sim,dev]"

echo ">> Running no-hardware tests"
env -u PYTHONPATH python -m pytest tests/ -q

echo ">> Dev venv ready: $VENV  (activate with: source $VENV/bin/activate)"
