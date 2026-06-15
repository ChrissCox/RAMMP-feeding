#!/usr/bin/env bash
# Jetson Orin bring-up (JetPack 6.x / L4T r36.4 / Ubuntu 22.04 / Python 3.10 / aarch64).
# NO Docker.
#
# Creates a venv that INHERITS JetPack's CUDA stack (torch / torchvision / CUDA OpenCV)
# via --system-site-packages -- those libs are deliberately NOT pinned in any extra, so
# pip will not shadow the JetPack builds with CPU/x86 wheels. Then installs the package
# + extras and the out-of-band Kortex SDK, and verifies with the no-hardware test suite.
#
# Env overrides:
#   FD_VENV         venv path                     (default: $HOME/fd-venv)
#   FD_EXTRAS       extras to install             (default: all)
#   FD_PYTHON       interpreter                   (default: python3)
#   FD_SKIP_KORTEX  set to 1 to skip the Kortex SDK install (e.g. offline / CI)
set -euo pipefail
cd "$(dirname "$0")/.."

VENV="${FD_VENV:-$HOME/fd-venv}"
EXTRAS="${FD_EXTRAS:-all}"
PYTHON="${FD_PYTHON:-python3}"
KORTEX_WHL="kortex_api-2.6.0.post3-py3-none-any.whl"
KORTEX_URL="https://artifactory.kinovaapps.com/artifactory/generic-public/kortex/API/2.6.0/${KORTEX_WHL}"

echo ">> Creating venv (inheriting system / JetPack site-packages): $VENV"
"$PYTHON" -m venv --system-site-packages "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -U pip

echo ">> Installing feeding_deployment[$EXTRAS]"
# torch/torchvision/CUDA OpenCV come from JetPack via --system-site-packages.
pip install -e ".[$EXTRAS]"

if [ "${FD_SKIP_KORTEX:-0}" = "1" ]; then
  echo ">> Skipping Kortex SDK install (FD_SKIP_KORTEX=1)"
elif python -c "import kortex_api" 2>/dev/null; then
  echo ">> kortex_api already importable; ensuring a Py3.10-compatible protobuf"
  pip install "protobuf>=3.19,<3.21" deprecated
else
  echo ">> Installing the Kortex SDK (pure-python wheel; --no-deps avoids its broken"
  echo "   protobuf==3.5.1 pin, which is incompatible with Python 3.10)"
  curl -fL -o "/tmp/${KORTEX_WHL}" "$KORTEX_URL"
  pip install --no-deps "/tmp/${KORTEX_WHL}"
  pip install "protobuf>=3.19,<3.21" deprecated
fi

echo ">> Verifying (no hardware, no ROS)"
env -u PYTHONPATH python -m pytest tests/ -q

cat <<'NOTE'

>> Jetson venv ready. Next:
   - RealSense: ensure udev rules + a USB3 connection (see docs/deploy.md). The
     pyrealsense2 wheel uses the user-space backend, so no kernel patch is needed for
     depth/color.
   - The arm is reached over Kortex at 192.168.1.10:10000; the RPC bus is loopback on
     the Jetson (FD_ARM_RPC_HOST defaults to 127.0.0.1).
   - Start the arm + safety server:
       python -m feeding_deployment.control.robot_controller.arm_server
     (or fake_arm_server for no-hardware bring-up).
   See docs/deploy.md for the full runbook.
NOTE
