"""Base class for the no-ROS safety monitors (watchdog, bulldog).

A monitor connects to the shared ``SafetyState`` + ``ArmInterface`` over the
``ArmManager`` RPC (or takes them injected, for tests), polls the safety bus each cycle
via ``evaluate()``, and trips ``ArmInterface.emergency_stop()`` on any anomaly. There is
a startup grace period so heartbeat-staleness checks don't fire before producers spin up.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from feeding_deployment.control.robot_controller.arm_interface import (
    ArmManager,
    NUC_HOSTNAME,
    ARM_RPC_PORT,
    RPC_AUTHKEY,
)
from feeding_deployment.safety.safety_state import register_safety_client
from feeding_deployment.safety.utils import AnomalyStatus


class SafetyMonitor:
    """Shared connect / trip / run loop. Subclasses implement ``evaluate()``."""

    name = "monitor"
    run_frequency = 1000  # Hz

    def __init__(self, arm_interface=None, safety_state=None, startup_grace_s: float = 5.0):
        if arm_interface is not None and safety_state is not None:
            # Injected (tests / in-process use).
            self.manager = None
            self._arm_interface = arm_interface
            self._safety_state = safety_state
        else:
            # Production: connect to the arm/safety RPC server.
            ArmManager.register("ArmInterface")
            register_safety_client()
            self.manager = ArmManager(
                address=(NUC_HOSTNAME, ARM_RPC_PORT), authkey=RPC_AUTHKEY
            )
            self.manager.connect()
            self._arm_interface = self.manager.ArmInterface()
            self._safety_state = self.manager.SafetyState()

        # Anomaly log. Overridable via FD_SAFETY_LOG_DIR so tests / installed deployments
        # don't write into the package source tree (default keeps the legacy location).
        log_dir = Path(
            os.environ.get(
                "FD_SAFETY_LOG_DIR", Path(__file__).parent.parent / "integration" / "log"
            )
        )
        self.execution_log_path = log_dir / "execution_log.txt"
        self._start = time.time()
        self._grace = startup_grace_s
        self._stop = False

    def past_grace(self) -> bool:
        return (time.time() - self._start) >= self._grace

    def evaluate(self) -> "AnomalyStatus":
        """Return the current AnomalyStatus by polling self._safety_state."""
        raise NotImplementedError

    def check_status(self) -> "AnomalyStatus":
        self._arm_interface.is_alive()  # liveness probe to the arm server
        anomaly = self.evaluate()
        if anomaly != AnomalyStatus.NO_ANOMALY:
            self._trip(anomaly)
        self._safety_state.set_status(self.name, anomaly == AnomalyStatus.NO_ANOMALY)
        return anomaly

    def _trip(self, anomaly: "AnomalyStatus") -> None:
        message = AnomalyStatus.get_error_message(anomaly)
        print(f"[{self.name}] anomaly detected: {anomaly} -- {message}")
        try:
            self._arm_interface.emergency_stop()
        except Exception as exc:  # already-active e-stop, etc. -- non-fatal here
            print(f"[{self.name}] emergency_stop raised (already stopped?): {exc}")
        try:
            self.execution_log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.execution_log_path, "a") as log:
                log.write(f"[{self.name}] Anomaly Detected: {message}\n")
        except OSError:
            pass

    def run(self) -> None:
        period = 1.0 / self.run_frequency
        while not self._stop:
            start = time.time()
            if self.check_status() != AnomalyStatus.NO_ANOMALY:
                break  # tripped -> stop monitoring (arm is e-stopped)
            time.sleep(max(0.0, period - (time.time() - start)))

    def stop(self) -> None:
        self._stop = True
