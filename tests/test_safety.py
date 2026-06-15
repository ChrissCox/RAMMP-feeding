"""No-hardware tests for the de-ROSed safety cluster (SafetyState bus + monitors).

Covers the SafetyState bus, the watchdog/bulldog anomaly logic against a local
ArmInterface(FakeArm), and one end-to-end RPC trip (report e-stop -> bulldog -> arm
e-stop latches) over the FakeArm server subprocess. No Kinova, no pyaudio buttons.
"""

from __future__ import annotations

import time

import pytest
import multiprocess as mp

from feeding_deployment.control.robot_controller.arm_interface import (
    ArmInterface,
    ArmManager,
    RPC_AUTHKEY,
)
from feeding_deployment.control.robot_controller.fake_arm import FakeArm
from feeding_deployment.control.robot_controller import fake_arm_server
from feeding_deployment.safety.safety_state import SafetyState, register_safety_client
from feeding_deployment.safety.bulldog import BullDog
from feeding_deployment.safety.watchdog import WatchDog
from feeding_deployment.safety.utils import AnomalyStatus


# --------------------------------------------------------------------------------------
# SafetyState unit tests
# --------------------------------------------------------------------------------------
def test_estop_heartbeat_and_latch():
    s = SafetyState()
    assert s.estop_age("user") == float("inf")  # never reported
    s.report_estop("user", False)
    assert s.estop_age("user") < 1.0
    assert s.estop_pressed("user") is False
    s.report_estop("user", True)
    assert s.estop_pressed("user") is True
    s.report_estop("user", False)  # heartbeat without press keeps the latch
    assert s.estop_pressed("user") is True


def test_transfer_button_consume():
    s = SafetyState()
    assert s.consume_transfer_button() is False
    s.report_transfer_button()
    assert s.consume_transfer_button() is True
    assert s.consume_transfer_button() is False  # one-shot, cleared


def test_collision_and_enable():
    s = SafetyState()
    assert s.collision_detected() is False
    s.report_collision_free(True)
    assert s.collision_detected() is False
    s.report_collision_free(False)
    assert s.collision_detected() is True  # latched
    s.set_collision_sensor_enabled(False)
    assert s.is_collision_sensor_enabled() is False


def test_invalid_estop_channel():
    with pytest.raises(ValueError):
        SafetyState().report_estop("bogus", True)


# --------------------------------------------------------------------------------------
# Monitor logic (local ArmInterface(FakeArm), no RPC) -- grace=0 so staleness is live
# --------------------------------------------------------------------------------------
def _fresh_bulldog():
    safety = SafetyState()
    arm = ArmInterface(FakeArm())
    safety.report_estop("user", False)
    safety.report_estop("experimentor", False)
    return BullDog(arm_interface=arm, safety_state=safety, startup_grace_s=0.0), safety, arm


def test_bulldog_ok_when_estops_fresh_and_unpressed():
    dog, _safety, arm = _fresh_bulldog()
    assert dog.check_status() == AnomalyStatus.NO_ANOMALY
    assert arm.emergency_stop_active is False


def test_bulldog_trips_on_estop_pressed():
    dog, safety, arm = _fresh_bulldog()
    safety.report_estop("user", True)
    assert dog.check_status() == AnomalyStatus.USER_ESTOP_PRESSED
    assert arm.emergency_stop_active is True
    with pytest.raises(Exception):  # arm refuses commands once e-stopped
        arm.set_joint_position([0.0] * 7)


def test_bulldog_trips_on_stale_heartbeat():
    safety = SafetyState()
    arm = ArmInterface(FakeArm())
    # Never report an e-stop heartbeat -> age == inf > threshold (past grace).
    dog = BullDog(arm_interface=arm, safety_state=safety, startup_grace_s=0.0)
    assert dog.check_status() in (
        AnomalyStatus.USER_ESTOP_FREQUENCY,
        AnomalyStatus.EXPERIMENTOR_ESTOP_FREQUENCY,
    )
    assert arm.emergency_stop_active is True


def test_bulldog_grace_suppresses_staleness():
    safety = SafetyState()
    arm = ArmInterface(FakeArm())
    dog = BullDog(arm_interface=arm, safety_state=safety, startup_grace_s=10.0)
    assert dog.check_status() == AnomalyStatus.NO_ANOMALY  # within grace
    assert arm.emergency_stop_active is False


def _fresh_watchdog():
    safety = SafetyState()
    arm = ArmInterface(FakeArm())
    safety.report_camera(False)
    safety.report_collision_free(True)
    return WatchDog(arm_interface=arm, safety_state=safety, startup_grace_s=0.0), safety, arm


def test_watchdog_ok_when_sensors_fresh():
    dog, _safety, arm = _fresh_watchdog()
    assert dog.check_status() == AnomalyStatus.NO_ANOMALY
    assert arm.emergency_stop_active is False


def test_watchdog_trips_on_collision():
    dog, safety, arm = _fresh_watchdog()
    safety.report_collision_free(False)
    assert dog.check_status() == AnomalyStatus.COLLISION_FREE_UNEXPECTED
    assert arm.emergency_stop_active is True


def test_watchdog_trips_on_camera_unexpected():
    dog, safety, arm = _fresh_watchdog()
    safety.report_camera(True)
    assert dog.check_status() == AnomalyStatus.CAMERA_UNEXPECTED
    assert arm.emergency_stop_active is True


# --------------------------------------------------------------------------------------
# End-to-end over the RPC: report e-stop -> bulldog -> arm e-stop latches on the server
# --------------------------------------------------------------------------------------
_next_port = [5070]


def _connect(host, port, authkey, timeout=20.0):
    ArmManager.register("ArmInterface")
    register_safety_client()
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            manager = ArmManager(address=(host, port), authkey=authkey)
            manager.connect()
            return manager, manager.ArmInterface(), manager.SafetyState()
        except Exception as exc:
            last = exc
            time.sleep(0.2)
    raise RuntimeError(f"could not connect to fake server: {last}")


@pytest.fixture
def rpc_proxies():
    host, port = "127.0.0.1", _next_port[0]
    _next_port[0] += 1
    proc = mp.Process(
        target=fake_arm_server.serve, args=(host, port, RPC_AUTHKEY), daemon=True
    )
    proc.start()
    try:
        _m, arm, safety = _connect(host, port, RPC_AUTHKEY)
        yield arm, safety
    finally:
        proc.terminate()
        proc.join(timeout=5)


def test_estop_trips_arm_end_to_end_over_rpc(rpc_proxies):
    arm, safety = rpc_proxies
    bulldog = BullDog(arm_interface=arm, safety_state=safety, startup_grace_s=0.0)

    # Producer side: a fresh, unpressed heartbeat -> no anomaly.
    safety.report_estop("user", False)
    safety.report_estop("experimentor", False)
    assert bulldog.check_status() == AnomalyStatus.NO_ANOMALY

    # Press the user e-stop -> bulldog trips the arm over RPC.
    safety.report_estop("user", True)
    assert bulldog.check_status() == AnomalyStatus.USER_ESTOP_PRESSED

    # The arm e-stop latched on the server: further commands are refused.
    with pytest.raises(Exception):
        arm.set_joint_position([0.0] * 7)
