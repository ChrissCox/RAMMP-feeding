"""Polls the two physical e-stop buttons (user + experimenter) and reports their state
to the shared SafetyState bus over the ArmManager RPC (no ROS).

The button hardware (audio-jack edge detection via pyaudio) is unchanged; only the ROS
Bool publishers are replaced by SafetyState.report_estop() heartbeats.
"""

import argparse
import time

import pyaudio

from feeding_deployment.control.robot_controller.arm_interface import (
    ArmManager,
    NUC_HOSTNAME,
    ARM_RPC_PORT,
    RPC_AUTHKEY,
)
from feeding_deployment.safety.button import Button as EStop
from feeding_deployment.safety.safety_state import register_safety_client

ESTOP_FREQUENCY = 100  # Hz


class EStopsPublisher:
    def __init__(self, user_estop_id: int, experimentor_estop_id: int, safety_state=None):
        self.user_estop = EStop(user_estop_id)
        self.experimentor_estop = EStop(experimentor_estop_id)
        if safety_state is None:
            register_safety_client()
            self.manager = ArmManager(
                address=(NUC_HOSTNAME, ARM_RPC_PORT), authkey=RPC_AUTHKEY
            )
            self.manager.connect()
            self._safety_state = self.manager.SafetyState()
        else:
            self.manager = None
            self._safety_state = safety_state
        self._stop = False

    def run(self):
        period = 1.0 / ESTOP_FREQUENCY
        while not self._stop:
            start_time = time.time()
            user_pressed = self.user_estop.check()
            experimentor_pressed = self.experimentor_estop.check()

            # Heartbeat both channels every cycle; the press latches server-side.
            self._safety_state.report_estop("user", user_pressed)
            self._safety_state.report_estop("experimentor", experimentor_pressed)

            if user_pressed:
                print("User E-Stop pressed")
            if experimentor_pressed:
                print("Experimentor E-Stop pressed")

            time.sleep(max(0.0, period - (time.time() - start_time)))

    def stop(self):
        self._stop = True


def _list_input_devices():
    audio = pyaudio.PyAudio()
    for i in range(audio.get_device_count()):
        info = audio.get_device_info_by_index(i)
        if info["maxInputChannels"] > 0:
            print(f"Device {i}: {info['name']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--user_id", type=int)
    parser.add_argument("--exp_id", type=int)
    args = parser.parse_args()

    if args.user_id is None or args.exp_id is None:
        _list_input_devices()
        raise ValueError("Please provide the input device index (--user_id / --exp_id)")

    EStopsPublisher(user_estop_id=args.user_id, experimentor_estop_id=args.exp_id).run()
