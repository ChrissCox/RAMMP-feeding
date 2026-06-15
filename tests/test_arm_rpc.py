"""No-hardware test of the arm RPC path.

Spins the FakeArm-backed ArmManager server in a subprocess and drives it through the
genuine multiprocess BaseManager proxy + the real ArmInterface logic (assertions, e-stop
latching, command logging). No Kinova hardware, no arm motion -- the fake only mutates
in-memory state. Mirrors the real deployment topology (separate server process, loopback).
"""

from __future__ import annotations

import time

import numpy as np
import pytest

# Use the `multiprocess` fork (same transport the RPC uses), not stdlib multiprocessing.
import multiprocess as mp

from feeding_deployment.control.robot_controller import fake_arm_server
from feeding_deployment.control.robot_controller.arm_interface import (
    ArmManager,
    RPC_AUTHKEY,
)

TEST_HOST = "127.0.0.1"
# Distinct port per test in a run, so a just-terminated server's port isn't reused
# (avoids TIME_WAIT bind clashes).
_next_port = [5060]


def _connect(host, port, authkey, timeout=20.0):
    ArmManager.register("ArmInterface")  # client side: no callable, just the proxy factory
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            manager = ArmManager(address=(host, port), authkey=authkey)
            manager.connect()
            return manager, manager.ArmInterface()
        except Exception as exc:  # connection refused until the server is serving
            last = exc
            time.sleep(0.2)
    raise RuntimeError(f"could not connect to fake arm server on {host}:{port}: {last}")


@pytest.fixture
def arm_proxy():
    port = _next_port[0]
    _next_port[0] += 1
    proc = mp.Process(
        target=fake_arm_server.serve, args=(TEST_HOST, port, RPC_AUTHKEY), daemon=True
    )
    proc.start()
    try:
        _manager, proxy = _connect(TEST_HOST, port, RPC_AUTHKEY)
        yield proxy
    finally:
        proc.terminate()
        proc.join(timeout=5)


def test_get_state_round_trips(arm_proxy):
    state = arm_proxy.get_state()
    assert {"position", "velocity", "effort", "ee_pos", "gripper_pos"} <= set(state)
    assert len(state["position"]) == 7
    assert len(state["ee_pos"]) == 7


def test_is_alive(arm_proxy):
    assert arm_proxy.is_alive() is True


def test_set_joint_position_updates_state(arm_proxy):
    target = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    arm_proxy.set_joint_position(target)
    assert np.allclose(arm_proxy.get_state()["position"], target)


def test_gripper_open_close(arm_proxy):
    arm_proxy.close_gripper()
    assert arm_proxy.get_state()["gripper_pos"] == 1.0
    arm_proxy.open_gripper()
    assert arm_proxy.get_state()["gripper_pos"] == 0.0


def test_emergency_stop_latches_and_refuses_commands(arm_proxy):
    arm_proxy.emergency_stop()
    # Once e-stopped, command methods assert and the exception propagates over RPC.
    with pytest.raises(Exception):
        arm_proxy.set_joint_position([0.0] * 7)
    # A second e-stop is also refused (already active).
    with pytest.raises(Exception):
        arm_proxy.emergency_stop()
    # get_state has no e-stop assertion, so it still works.
    assert arm_proxy.get_state() is not None
