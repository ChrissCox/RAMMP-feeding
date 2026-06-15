"""No-hardware ArmManager RPC server backed by FakeArm.

Mirrors ``arm_server.py`` but injects ``FakeArm`` instead of constructing
``KinovaArm`` (which pings/connects to the real robot at import time). This lets the
RPC / safety / perception clients run against the genuine ``ArmInterface`` + multiprocess
``BaseManager`` transport with no Kinova hardware -- for CI, dev, and bring-up.

Run standalone:  python -m feeding_deployment.control.robot_controller.fake_arm_server
Override host/port/authkey via FD_ARM_RPC_HOST / FD_ARM_RPC_PORT / FD_ARM_RPC_AUTHKEY.
"""

from __future__ import annotations

from feeding_deployment.control.robot_controller.arm_interface import (
    ArmInterface,
    ArmManager,
    ARM_RPC_HOST,
    ARM_RPC_PORT,
    RPC_AUTHKEY,
)
from feeding_deployment.control.robot_controller.fake_arm import FakeArm
from feeding_deployment.safety.safety_state import SafetyState, register_safety_server


def serve(host: str = ARM_RPC_HOST, port: int = ARM_RPC_PORT, authkey: bytes = RPC_AUTHKEY) -> None:
    """Build ArmInterface(FakeArm()) + SafetyState, register both, serve (blocking)."""
    arm_interface_instance = ArmInterface(FakeArm())
    ArmManager.register("ArmInterface", lambda: arm_interface_instance)
    register_safety_server(SafetyState())
    manager = ArmManager(address=(host, port), authkey=authkey)
    server = manager.get_server()
    print(f"Fake arm manager server started at {host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    serve()
