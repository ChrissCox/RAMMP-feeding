"""Shared safety bus over the multiprocess BaseManager RPC (no ROS).

This replaces the ROS ``Bool`` topics that wired the safety cluster together. A single
``SafetyState`` instance is registered on the arm ``ArmManager`` (served by the same
process that owns the arm + its e-stop authority). Producers push state in; monitors
poll it and trip ``ArmInterface.emergency_stop()``.

Heartbeat model: the ROS monitors counted message arrivals per second to detect a dead
sensor/publisher. BaseManager has no push, so producers instead call ``report_*`` at
their native rate and the server STAMPS the time; monitors check **staleness** (time
since last report) against a per-channel max. Anomaly flags (e-stop pressed, collision,
camera-unexpected) are latched until cleared, matching the original trip-and-stop
behaviour. All methods are thread-safe (the BaseManager server dispatches one handler
thread per request).
"""

from __future__ import annotations

import threading
import time

# Max staleness (seconds) before a channel's heartbeat is considered dead. Derived from
# the original expected rates / arrival-count thresholds, expressed as a polling bound.
ESTOP_MAX_STALENESS = 0.2  # e-stop buttons stream ~60 Hz
CAMERA_MAX_STALENESS = 0.5  # camera ~30 Hz
COLLISION_MAX_STALENESS = 0.2  # collision sensor ~350 Hz

ESTOP_CHANNELS = ("user", "experimentor")


class SafetyState:
    """Thread-safe shared safety state. Registered as an RPC typeid on the manager."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        # e-stop: per-channel latched "pressed" + last-report timestamp (heartbeat).
        self._estop_pressed = {ch: False for ch in ESTOP_CHANNELS}
        self._estop_last = {ch: 0.0 for ch in ESTOP_CHANNELS}
        # transfer button: a one-shot "pressed" event, cleared on consume.
        self._transfer_pressed = False
        # collision: latched "collision detected" + heartbeat + enable flag.
        self._collision_detected = False
        self._collision_last = 0.0
        self._collision_sensor_enabled = True
        # camera/perception: latched "unexpected" + heartbeat.
        self._camera_unexpected = False
        self._camera_last = 0.0
        # monitor health flags (published for any UI / introspection).
        self._status = {"watchdog": True, "bulldog": True}

    # --- e-stop --------------------------------------------------------------
    def report_estop(self, channel: str, pressed: bool) -> None:
        """Producer: e-stop button heartbeat + latch on press."""
        with self._lock:
            if channel not in self._estop_pressed:
                raise ValueError(f"unknown e-stop channel: {channel}")
            self._estop_last[channel] = time.time()
            if pressed:
                self._estop_pressed[channel] = True

    def estop_pressed(self, channel: str) -> bool:
        with self._lock:
            return self._estop_pressed[channel]

    def estop_age(self, channel: str) -> float:
        """Seconds since the last report on this channel (inf if never)."""
        with self._lock:
            last = self._estop_last[channel]
            return float("inf") if last == 0.0 else time.time() - last

    # --- transfer button -----------------------------------------------------
    def report_transfer_button(self) -> None:
        with self._lock:
            self._transfer_pressed = True

    def consume_transfer_button(self) -> bool:
        """Return whether the transfer button was pressed, clearing the event."""
        with self._lock:
            pressed = self._transfer_pressed
            self._transfer_pressed = False
            return pressed

    # --- collision -----------------------------------------------------------
    def report_collision_free(self, is_free: bool) -> None:
        """Producer: collision-sensor heartbeat; latch a detected collision."""
        with self._lock:
            self._collision_last = time.time()
            if not is_free:
                self._collision_detected = True

    def collision_detected(self) -> bool:
        with self._lock:
            return self._collision_detected

    def collision_free_age(self) -> float:
        with self._lock:
            last = self._collision_last
            return float("inf") if last == 0.0 else time.time() - last

    def set_collision_sensor_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._collision_sensor_enabled = bool(enabled)

    def is_collision_sensor_enabled(self) -> bool:
        with self._lock:
            return self._collision_sensor_enabled

    # --- camera / perception -------------------------------------------------
    def report_camera(self, unexpected: bool) -> None:
        with self._lock:
            self._camera_last = time.time()
            if unexpected:
                self._camera_unexpected = True

    def camera_unexpected(self) -> bool:
        with self._lock:
            return self._camera_unexpected

    def camera_age(self) -> float:
        with self._lock:
            last = self._camera_last
            return float("inf") if last == 0.0 else time.time() - last

    # --- monitor status ------------------------------------------------------
    def set_status(self, monitor: str, ok: bool) -> None:
        with self._lock:
            self._status[monitor] = bool(ok)

    def get_status(self, monitor: str) -> bool:
        with self._lock:
            return self._status.get(monitor, False)

    # --- introspection / tests ----------------------------------------------
    def snapshot(self) -> dict:
        with self._lock:
            return {
                "estop_pressed": dict(self._estop_pressed),
                "transfer_pressed": self._transfer_pressed,
                "collision_detected": self._collision_detected,
                "collision_sensor_enabled": self._collision_sensor_enabled,
                "camera_unexpected": self._camera_unexpected,
                "status": dict(self._status),
            }


# --- BaseManager registration helpers ---------------------------------------
# SafetyState rides on the SAME ArmManager the arm uses, so a single server process
# (arm_server / fake_arm_server) owns both the arm and the safety state. Servers
# register with a factory; clients register the bare typeid to get a proxy.

SAFETY_STATE_TYPEID = "SafetyState"


def register_safety_server(instance: SafetyState) -> None:
    from feeding_deployment.control.robot_controller.arm_interface import ArmManager

    ArmManager.register(SAFETY_STATE_TYPEID, lambda: instance)


def register_safety_client() -> None:
    from feeding_deployment.control.robot_controller.arm_interface import ArmManager

    ArmManager.register(SAFETY_STATE_TYPEID)
