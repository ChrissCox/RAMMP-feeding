# Jetson deployment runbook (no Docker, no ROS)

Bring-up for the feeding/drinking stack on the Jetson Orin. Uses a host **virtual
environment** (no container) and the in-repo `multiprocess` RPC (no ROS). Install
details/rationale live in [packaging.md](packaging.md); this is the operational runbook.

## Target

| | |
|---|---|
| Compute | Jetson Orin NX 16GB (Seeed J401), JetPack 6.2.1, L4T r36.4, Python 3.10, aarch64 |
| Arm | Kinova Gen3 7-DOF @ `192.168.1.10`, Kortex TCP `10000` (UDP `10001`), `admin/admin` |
| Jetson NIC | static `192.168.1.11` on `enP1p1s0` (same subnet as the arm) |
| Camera | RealSense D435if over USB3 |

## 1. Host prerequisites (one-time, needs sudo)

- **Network**: give `enP1p1s0` the static IP `192.168.1.11/24` so the Jetson and arm
  share the subnet. Verify with `ping 192.168.1.10`.
- **RealSense udev + USB3**: install the RealSense udev rules (e.g. librealsense's
  `setup_udev_rules.sh`, or the rule file `99-realsense-libusb.rules` under
  `/etc/udev/rules.d/`), then `sudo udevadm control --reload-rules && sudo udevadm
  trigger`. Use a USB3-A port + cable (`lsusb -t` should show `5000M`). The
  `pyrealsense2` wheel uses the user-space backend, so **no kernel patch** is needed for
  depth/color streams.
- **JetPack PyTorch**: the perception/FLAIR stacks need `torch`/`torchvision` from
  JetPack (CUDA build). They are inherited via `--system-site-packages` (below) and are
  intentionally not pinned by this package.

## 2. Install

```bash
git clone <this repo> && cd RAMMP-feeding
./scripts/setup_jetson.sh           # venv at ~/fd-venv, extras=all, + Kortex SDK
source ~/fd-venv/bin/activate
```

`setup_jetson.sh` creates a `--system-site-packages` venv, `pip install -e ".[all]"`,
installs the Kortex SDK out-of-band (`--no-deps` + a working protobuf), and runs the
no-hardware test suite. Override with `FD_VENV`, `FD_EXTRAS`, `FD_SKIP_KORTEX=1`.

No-hardware dev box instead: `./scripts/setup_dev.sh` (sim + dev only).

## 3. Run

The arm RPC is an inter-process bus, loopback by default (`FD_ARM_RPC_HOST=127.0.0.1`).
Start the server that owns the arm + safety state, then the safety + app processes:

```bash
# 1) arm + safety server (owns the Kinova + the SafetyState bus + e-stop authority)
python -m feeding_deployment.control.robot_controller.arm_server

# 2) safety producers + monitors (each its own process; connect over the RPC)
python -m feeding_deployment.safety.estops_publisher --user_id <i> --exp_id <j>
python -m feeding_deployment.safety.transfer_button_listener --button_id <k>
python -m feeding_deployment.safety.collision_sensor
python -m feeding_deployment.safety.bulldog        # user/experimenter e-stop monitor
python -m feeding_deployment.safety.watchdog       # camera/collision monitor

# 3) the feeding/drinking app (integration/run.py)
```

A monitor trips `ArmInterface.emergency_stop()` on any anomaly (button pressed, a sensor
heartbeat going stale, or a detected collision); the latch persists until the server is
restarted.

## 4. No-hardware bring-up (CI / dev / pre-lab)

Swap the real arm server for the fake one — everything else (RPC, safety, perception)
runs unchanged against `FakeArm`:

```bash
python -m feeding_deployment.control.robot_controller.fake_arm_server
./scripts/run_tests.sh              # 29 no-hardware tests (ROS-free)
```

## Notes

- Run tests via `scripts/run_tests.sh` — it clears `PYTHONPATH` so a sourced ROS install
  on the host can't leak in and break collection. (The Jetson deployment has no ROS.)
- Logs: set `FD_ARM_LOG_DIR` / `FD_SAFETY_LOG_DIR` to keep arm/safety command logs out of
  the package tree (defaults stay in-tree for back-compat).
