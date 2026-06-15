"""Polls the physical transfer button and reports presses to the shared SafetyState bus
over the ArmManager RPC (no ROS).

The button hardware (audio-jack edge detection via pyaudio) is unchanged; the ROS Bool
publisher on /transfer_button is replaced by SafetyState.report_transfer_button().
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
from feeding_deployment.safety.button import Button
from feeding_deployment.safety.safety_state import register_safety_client

BUTTON_CHECK_FREQUENCY = 100  # Hz


class TransferButtonListener:
    def __init__(self, button_id: int, safety_state=None):
        self.button = Button(button_id)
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
        period = 1.0 / BUTTON_CHECK_FREQUENCY
        while not self._stop:
            start_time = time.time()
            if self.button.check():
                print("Transfer button pressed")
                self._safety_state.report_transfer_button()
                self.button.reset()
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
    parser.add_argument("--button_id", type=int)
    args = parser.parse_args()

    if args.button_id is None:
        _list_input_devices()
        raise ValueError("Please provide the input device index (--button_id)")

    TransferButtonListener(button_id=args.button_id).run()
