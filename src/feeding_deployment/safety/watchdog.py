"""Client-side watchdog: validates that the camera + collision sensors are streaming
and within range, tripping the arm e-stop otherwise.

De-ROSed: instead of subscribing to /camera/color/camera_info, /head_perception/
unexpected and /collision_free, it polls the shared SafetyState bus (heartbeat staleness
+ latched anomaly flags) over the ArmManager RPC. See feeding_deployment.safety.monitor.
"""

from __future__ import annotations

from feeding_deployment.safety.monitor import SafetyMonitor
from feeding_deployment.safety.safety_state import (
    CAMERA_MAX_STALENESS,
    COLLISION_MAX_STALENESS,
)
from feeding_deployment.safety.utils import AnomalyStatus

WATCHDOG_RUN_FREQUENCY = 1000  # Hz


class WatchDog(SafetyMonitor):
    name = "watchdog"
    run_frequency = WATCHDOG_RUN_FREQUENCY

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Make sure the collision sensor is enabled at startup.
        self._safety_state.set_collision_sensor_enabled(True)

    def evaluate(self) -> AnomalyStatus:
        # Heartbeat (staleness) checks -- only after producers have had time to start.
        if self.past_grace():
            if self._safety_state.camera_age() > CAMERA_MAX_STALENESS:
                return AnomalyStatus.CAMERA_FREQUENCY
            if self._safety_state.collision_free_age() > COLLISION_MAX_STALENESS:
                return AnomalyStatus.COLLISION_FREE_FREQUENCY
        # Latched anomaly flags.
        if self._safety_state.camera_unexpected():
            return AnomalyStatus.CAMERA_UNEXPECTED
        if self._safety_state.collision_detected():
            return AnomalyStatus.COLLISION_FREE_UNEXPECTED
        return AnomalyStatus.NO_ANOMALY


if __name__ == "__main__":
    WatchDog().run()
