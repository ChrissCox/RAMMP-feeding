"""No-hardware tests for the RealSense camera client.

Uses MockRealSenseClient exclusively — never opens a device — so it passes in CI and
on the dev box regardless of whether a camera is attached.
"""

from __future__ import annotations

import numpy as np
import pytest

from feeding_deployment.perception import realsense_client as rsc


def test_module_imports_without_camera() -> None:
    # Module must import whether or not pyrealsense2 is present.
    assert isinstance(rsc.PYREALSENSE2_IMPORTED, bool)


def test_make_camera_info_k_layout() -> None:
    info = rsc.make_camera_info(605.5, 605.4, 328.0, 251.3)
    assert len(info.K) == 9
    assert info.K[0] == 605.5  # fx
    assert info.K[4] == 605.4  # fy
    assert info.K[2] == 328.0  # cx
    assert info.K[5] == 251.3  # cy
    assert hasattr(info.header, "stamp")  # guarded ROS TF branches read this


def test_mock_get_frames_contract() -> None:
    color, depth, info = rsc.MockRealSenseClient().get_frames()
    assert color.shape == (rsc.DEFAULT_HEIGHT, rsc.DEFAULT_WIDTH, 3)
    assert color.dtype == np.uint8           # BGR uint8
    assert depth.shape == (rsc.DEFAULT_HEIGHT, rsc.DEFAULT_WIDTH)
    assert depth.dtype == np.float32         # mm, float32 so isnan() works
    assert len(info.K) == 9


def test_mock_get_camera_data_tuple() -> None:
    header, color, info, depth = rsc.MockRealSenseClient().get_camera_data()
    assert color.shape == (rsc.DEFAULT_HEIGHT, rsc.DEFAULT_WIDTH, 3)
    assert depth.shape == (rsc.DEFAULT_HEIGHT, rsc.DEFAULT_WIDTH)
    assert info.K[0] == rsc.FALLBACK_FX
    assert hasattr(header, "stamp")


def test_open_camera_returns_mock() -> None:
    assert isinstance(rsc.open_camera(mock=True), rsc.MockRealSenseClient)


def test_real_client_requires_pyrealsense2() -> None:
    if rsc.PYREALSENSE2_IMPORTED:
        pytest.skip("pyrealsense2 present; cannot exercise the guarded-absent path")
    with pytest.raises(RuntimeError):
        rsc.RealSenseClient()


def test_frames_satisfy_pixel2world_contract() -> None:
    """The mock's (depth mm, intrinsics) must deproject correctly via camera_utils.

    A uniform 500 mm plane should deproject to z == 0.5 m at the principal point,
    proving the client's units/intrinsics match what perception expects.
    """
    from feeding_deployment.utils.camera_utils import CustomCameraInfo, pixel2World

    _, color, info, depth = rsc.MockRealSenseClient().get_camera_data()
    # perception_interface converts the ROS-style .K into CustomCameraInfo:
    cam = CustomCameraInfo(fx=info.K[0], fy=info.K[4], cx=info.K[2], cy=info.K[5])

    ok, world = pixel2World(cam, image_x=320, image_y=240, depth_image=depth)
    assert ok
    assert world[2] == pytest.approx(0.5, abs=1e-6)  # 500 mm -> 0.5 m
