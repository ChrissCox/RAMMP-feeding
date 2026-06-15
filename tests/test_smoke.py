"""No-hardware, no-ROS smoke tests for the feeding_deployment package.

These must pass on a machine with neither the Kinova arm/RealSense nor ROS
installed. They are the minimal proof that the de-ROSed package is importable and
that the pybullet simulator scene-building path (the ``sim`` extra) works.

Run with a ROS-free environment (so ``/opt/ros/*`` does not leak onto PYTHONPATH)::

    python3 -m venv ~/fd-dev && source ~/fd-dev/bin/activate
    pip install -e ".[sim,dev]"
    env -u PYTHONPATH pytest tests/test_smoke.py
"""

from __future__ import annotations

from pathlib import Path

import yaml


def _wheelchair_config() -> Path:
    """Locate the packaged wheelchair scene config (works for editable + wheel)."""
    from feeding_deployment.simulation import scene_description

    return Path(scene_description.__file__).parent / "configs" / "wheelchair.yaml"


def test_import_package() -> None:
    import feeding_deployment  # noqa: F401


def test_import_simulation_without_ros() -> None:
    """The simulation subsystem must import without ROS present."""
    from feeding_deployment.simulation import scene_description  # noqa: F401
    from feeding_deployment.simulation import simulator  # noqa: F401


def test_wheelchair_config_is_packaged() -> None:
    assert _wheelchair_config().is_file(), f"missing config: {_wheelchair_config()}"


def test_wheelchair_config_wellformed() -> None:
    """Every entry must be a {type, values} block the builder understands."""
    raw = yaml.safe_load(_wheelchair_config().read_text())
    assert isinstance(raw, dict) and raw
    for key, value in raw.items():
        assert isinstance(value, dict), key
        assert value.get("type") in {"joint_positions", "ee_pose"}, (key, value)
        assert value.get("values") is not None, key
        if value["type"] == "ee_pose":
            assert len(value["values"]) == 7, key


def test_build_scene_from_wheelchair_config() -> None:
    """Build a SceneDescription from the packaged wheelchair.yaml (two-arg API).

    Exercises the regression fixed in step 3: the 2026-04 manipulation-pose fields
    are now kw_only-defaulted, so feeding/drinking scenes build from configs that
    omit them.
    """
    from feeding_deployment.simulation.scene_description import (
        SceneDescription,
        create_scene_description_from_config,
    )

    scene = create_scene_description_from_config(str(_wheelchair_config()), "feeding")
    assert isinstance(scene, SceneDescription)
    assert scene.scene_label == "wheelchair"
    assert scene.transfer_type == "feeding"
    # Manipulation-only poses absent from wheelchair.yaml default to None.
    assert scene.home_pos is None


def test_construct_simulator_headless() -> None:
    """Construct the pybullet simulator headless (DIRECT) and read state.

    Also validates that the bundled URDF/mesh assets load.
    """
    from feeding_deployment.simulation.scene_description import (
        create_scene_description_from_config,
    )
    from feeding_deployment.simulation.simulator import (
        FeedingDeploymentPyBulletSimulator,
    )

    scene = create_scene_description_from_config(str(_wheelchair_config()), "feeding")
    sim = FeedingDeploymentPyBulletSimulator(scene, use_gui=False, ignore_user=True)
    state = sim.get_current_state()
    assert state is not None
