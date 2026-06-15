#!/usr/bin/env bash
# Run the no-hardware / no-ROS test suite.
#
# Clears PYTHONPATH so a ROS install on the host (e.g. a sourced ROS 2 workspace) cannot
# leak onto sys.path and break pytest collection. Assumes the project venv is active
# (or that `python` resolves to it). Extra args are passed through to pytest.
set -euo pipefail
cd "$(dirname "$0")/.."
exec env -u PYTHONPATH python -m pytest tests/ "$@"
