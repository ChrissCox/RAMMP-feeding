"""A no-hardware stand-in for KinovaArm.

Implements exactly the duck-typed method surface that ``ArmInterface`` calls on its
``arm`` instance, so it is a drop-in replacement for ``KinovaArm`` when the real Kinova
is absent (CI, dev, no-hardware bring-up). It holds simple state and reflects the last
command back through ``get_state()``. NO Kortex, no network, no ping, no lock file, no
Pinocchio -- constructing it has zero side effects.

It does NOT command any real motion; it only mutates in-memory state. Use it via
``fake_arm_server`` (or inject it into ``ArmInterface`` directly) to exercise the RPC /
safety / perception paths without the robot.
"""

from __future__ import annotations

import numpy as np

NUM_JOINTS = 7
IDENTITY_EE_POSE = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]  # xyz + unit quaternion


class FakeArm:
    """Stateful, side-effect-free fake matching KinovaArm's consumed surface."""

    def __init__(self, num_joints: int = NUM_JOINTS) -> None:
        self._position = np.zeros(num_joints)
        self._velocity = np.zeros(num_joints)
        self._effort = np.zeros(num_joints)
        self._ee_pos = np.array(IDENTITY_EE_POSE, dtype=float)
        self._gripper_pos = 0.0
        self._speed_preset = "medium"
        self._tool = "fork"
        self._compliant = False

    # --- state ---------------------------------------------------------------
    def get_state(self) -> dict:
        return {
            "position": self._position.copy(),
            "velocity": self._velocity.copy(),
            "effort": self._effort.copy(),
            "ee_pos": self._ee_pos.copy(),
            "gripper_pos": self._gripper_pos,
        }

    # --- presets / config ----------------------------------------------------
    def home(self) -> None:
        self._position = np.zeros_like(self._position)

    def retract(self) -> None:
        self._position = np.zeros_like(self._position)

    def set_tool(self, tool: str) -> None:
        self._tool = tool

    def choose_from_speed_presets(self, speed: str) -> None:
        self._speed_preset = speed

    def get_speed_preset(self) -> str:
        return self._speed_preset

    # --- high-level motion (store last target) -------------------------------
    def move_angular(self, command_pos) -> None:
        self._position = np.asarray(command_pos, dtype=float)

    def move_angular_trajectory(self, trajectory_command) -> None:
        if len(trajectory_command):
            self._position = np.asarray(trajectory_command[-1], dtype=float)

    def move_cartesian(self, xyz, xyz_quat) -> None:
        self._ee_pos = np.asarray([*xyz, *xyz_quat], dtype=float)

    def move_cartesian_trajectory(self, trajectory_command) -> None:
        if len(trajectory_command):
            pos, quat = trajectory_command[-1]
            self._ee_pos = np.asarray([*pos, *quat], dtype=float)

    # --- gripper -------------------------------------------------------------
    def _gripper_position_command(self, gripper_pos) -> None:
        self._gripper_pos = float(gripper_pos)

    def open_gripper(self) -> None:
        self._gripper_pos = 0.0

    def close_gripper(self) -> None:
        self._gripper_pos = 1.0

    # --- compliant modes (no-ops; ArmInterface owns the flags/queue) ---------
    def switch_to_task_compliant_mode(self, command_queue, ext_event, int_event) -> None:
        self._compliant = True

    def switch_to_joint_compliant_mode(self, command_queue, ext_event, int_event) -> None:
        self._compliant = True

    def switch_out_of_compliant_mode(self) -> None:
        self._compliant = False

    # --- lifecycle -----------------------------------------------------------
    def stop(self) -> None:
        pass

    def disconnect(self) -> None:
        pass
