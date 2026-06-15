"""Senses arm collisions via joint force/torque vs a Pinocchio inverse-dynamics model.

De-ROSed: instead of subscribing to /robot_joint_states and publishing /collision_free,
it polls arm state from the ArmInterface RPC (the joint-state source) and reports the
collision-free result to the shared SafetyState bus. The enable flag is read from
SafetyState. The Pinocchio collision math (sense_collisions) is unchanged.
"""

from __future__ import annotations

import argparse
import math
import os
import time
from pathlib import Path

import numpy as np
import pinocchio as pin
from pybullet_helpers.joint import JointPositions, JointVelocities

from feeding_deployment.control.robot_controller.arm_interface import (
    ArmManager,
    NUC_HOSTNAME,
    ARM_RPC_PORT,
    RPC_AUTHKEY,
)
from feeding_deployment.safety.safety_state import register_safety_client

COLLISION_SENSOR_FREQUENCY = 100  # Hz (polls the arm RPC; was joint-state-driven)


class CollisionSensor:
    """See module docstring."""

    COLLISION_THRESHOLD = 100.0

    def __init__(self, arm_interface=None, safety_state=None):
        self._print_once = True
        self.file_path = str(
            Path(__file__).parent.parent / "control" / "robot_controller" / "urdfs"
        )
        self.model = pin.buildModelFromUrdf(
            os.path.join(self.file_path, "gen3_robotiq_2f_85.urdf")
        )
        self.data = self.model.createData()
        self.q_pin = np.zeros(self.model.nq)

        if arm_interface is not None and safety_state is not None:
            self.manager = None
            self._arm_interface = arm_interface
            self._safety_state = safety_state
        else:
            ArmManager.register("ArmInterface")
            register_safety_client()
            self.manager = ArmManager(
                address=(NUC_HOSTNAME, ARM_RPC_PORT), authkey=RPC_AUTHKEY
            )
            self.manager.connect()
            self._arm_interface = self.manager.ArmInterface()
            self._safety_state = self.manager.SafetyState()
        self._stop = False

    def step(self) -> None:
        """One detection cycle: read arm state, report collision-free to SafetyState."""
        if not self._safety_state.is_collision_sensor_enabled():
            self._safety_state.report_collision_free(True)
            return

        state = self._arm_interface.get_state()
        has_collision = self.sense_collisions(
            state["position"], state["velocity"], state["effort"]
        )
        self._safety_state.report_collision_free(not has_collision)
        if has_collision and self._print_once:
            print("Collision detected by CollisionSensor")
            self._print_once = False

    def run(self) -> None:
        period = 1.0 / COLLISION_SENSOR_FREQUENCY
        while not self._stop:
            start = time.time()
            self.step()
            time.sleep(max(0.0, period - (time.time() - start)))

    def stop(self) -> None:
        self._stop = True

    def sense_collisions(
        self,
        joint_positions: JointPositions,
        joint_velocities: JointVelocities,
        torque_readings: JointPositions,
    ) -> bool:
        """Senses collisions with the environment (Pinocchio RNEA vs measured torque)."""
        if np.linalg.norm(torque_readings) < 1e-6:
            # No torque readings means joint compliant mode is on.
            return False

        q_pin = np.array(
            [
                math.cos(joint_positions[0]),
                math.sin(joint_positions[0]),
                joint_positions[1],
                math.cos(joint_positions[2]),
                math.sin(joint_positions[2]),
                joint_positions[3],
                math.cos(joint_positions[4]),
                math.sin(joint_positions[4]),
                joint_positions[5],
                math.cos(joint_positions[6]),
                math.sin(joint_positions[6]),
            ]
        )
        dq = np.array(joint_velocities[:7])
        torque_reading = np.array(torque_readings[:7])

        gravity = pin.computeGeneralizedGravity(self.model, self.data, q_pin)
        torque_model = pin.rnea(self.model, self.data, q_pin, dq, np.zeros(7))

        error = np.abs(torque_reading - torque_model)
        max_error = np.max(error)

        return bool(max_error > self.COLLISION_THRESHOLD)


if __name__ == "__main__":
    argparse.ArgumentParser().parse_args()
    CollisionSensor().run()
