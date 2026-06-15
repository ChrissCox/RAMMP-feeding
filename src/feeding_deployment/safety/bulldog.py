"""Server-side watchdog (co-located on the Jetson): ensures the robot is not in a
user / experimenter emergency-stop state, tripping the arm e-stop otherwise.

De-ROSed: instead of subscribing to /user_estop and /experimentor_estop, it polls the
shared SafetyState bus (per-channel heartbeat staleness + latched "pressed" flags) over
the ArmManager RPC. The legacy SSH-to-NUC remote logging is dropped -- on the single-
Jetson deployment the monitor logs locally via SafetyMonitor. See
feeding_deployment.safety.monitor.
"""

from __future__ import annotations

from feeding_deployment.safety.monitor import SafetyMonitor
from feeding_deployment.safety.safety_state import ESTOP_CHANNELS, ESTOP_MAX_STALENESS
from feeding_deployment.safety.utils import AnomalyStatus

BULLDOG_RUN_FREQUENCY = 1000  # Hz

_FREQUENCY_ANOMALY = {
    "user": AnomalyStatus.USER_ESTOP_FREQUENCY,
    "experimentor": AnomalyStatus.EXPERIMENTOR_ESTOP_FREQUENCY,
}
_PRESSED_ANOMALY = {
    "user": AnomalyStatus.USER_ESTOP_PRESSED,
    "experimentor": AnomalyStatus.EXPERIMENTOR_ESTOP_PRESSED,
}


class BullDog(SafetyMonitor):
    name = "bulldog"
    run_frequency = BULLDOG_RUN_FREQUENCY

    def evaluate(self) -> AnomalyStatus:
        # Heartbeat (staleness) checks -- a dead e-stop publisher is itself an anomaly.
        if self.past_grace():
            for channel in ESTOP_CHANNELS:
                if self._safety_state.estop_age(channel) > ESTOP_MAX_STALENESS:
                    return _FREQUENCY_ANOMALY[channel]
        # Latched "pressed" flags.
        for channel in ESTOP_CHANNELS:
            if self._safety_state.estop_pressed(channel):
                return _PRESSED_ANOMALY[channel]
        return AnomalyStatus.NO_ANOMALY


if __name__ == "__main__":
    BullDog().run()
