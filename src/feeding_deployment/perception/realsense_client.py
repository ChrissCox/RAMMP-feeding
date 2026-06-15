"""No-ROS RealSense camera client (Intel D435if).

Replaces the ROS ``/camera/*`` topic source (and the external ``rs_ros.RealSenseROS``)
with a direct ``pyrealsense2`` capture. It emits frames in the exact shapes/units the
perception code assumes (see ``feeding_deployment.utils.camera_utils.pixel2World``):

- color : ``np.uint8`` ``(H, W, 3)`` in **BGR** order (perception runs cv2 / cv2.aruco
  on it and cv_bridge previously decoded ``bgr8``).
- depth : ``np.float32`` ``(H, W)``, **aligned to color**, in **millimetres**
  (RealSense native ``z16`` is uint16 mm; cast to float32 so ``isnan`` checks work; 0 =
  no reading).
- intrinsics : a ROS-CameraInfo-shaped object exposing ``.K`` (flat 9: ``[fx,0,cx,
  0,fy,cy, 0,0,1]``) plus a ``.header`` with a ``.stamp`` — the two attributes the
  perception modules read.

The module imports without ``pyrealsense2`` installed (guarded), and ships a
``MockRealSenseClient`` so the no-hardware test suite never touches a device. Use the
``open_camera`` factory to pick the real vs mock client.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

try:
    import pyrealsense2 as rs

    PYREALSENSE2_IMPORTED = True
except (ImportError, ModuleNotFoundError):
    rs = None
    PYREALSENSE2_IMPORTED = False

# D435if capture defaults for this rig.
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 480
DEFAULT_FPS = 30

# Known D435if color intrinsics @640x480 (handoff values). Used only as a fallback when
# the device intrinsics cannot be read (hardware absent / read error / mock client).
FALLBACK_FX = 605.5
FALLBACK_FY = 605.4
FALLBACK_CX = 328.0
FALLBACK_CY = 251.3

COLOR_OPTICAL_FRAME = "camera_color_optical_frame"


def make_camera_info(
    fx: float,
    fy: float,
    cx: float,
    cy: float,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    frame_id: str = COLOR_OPTICAL_FRAME,
) -> SimpleNamespace:
    """Build a ROS-CameraInfo-shaped intrinsics object (``.K`` + ``.header``).

    ``K`` uses the ROS layout ``[fx, 0, cx, 0, fy, cy, 0, 0, 1]`` so perception code can
    read ``K[0]=fx``, ``K[4]=fy``, ``K[2]=cx``, ``K[5]=cy``. Plain ``SimpleNamespace`` so
    it is dependency-free and picklable (the gesture-recording path pickles frames).
    """
    k = [fx, 0.0, cx, 0.0, fy, cy, 0.0, 0.0, 1.0]
    header = SimpleNamespace(stamp=SimpleNamespace(secs=0, nsecs=0), frame_id=frame_id)
    return SimpleNamespace(K=k, header=header, width=width, height=height)


class RealSenseClient:
    """Live D435if capture over ``pyrealsense2`` (depth aligned to color)."""

    def __init__(
        self,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        fps: int = DEFAULT_FPS,
        use_device_intrinsics: bool = True,
    ) -> None:
        if not PYREALSENSE2_IMPORTED:
            raise RuntimeError(
                "pyrealsense2 is not installed; install the `camera` extra on the "
                "Jetson, or use MockRealSenseClient / open_camera(mock=True) for tests."
            )
        self.width = width
        self.height = height
        self.pipeline = rs.pipeline()
        config = rs.config()
        config.enable_stream(rs.stream.color, width, height, rs.format.bgr8, fps)
        config.enable_stream(rs.stream.depth, width, height, rs.format.z16, fps)
        profile = self.pipeline.start(config)
        # Align depth into the color frame so depth[y, x] matches color[y, x].
        self.align = rs.align(rs.stream.color)
        self._camera_info = (
            self._read_device_intrinsics(profile)
            if use_device_intrinsics
            else make_camera_info(FALLBACK_FX, FALLBACK_FY, FALLBACK_CX, FALLBACK_CY,
                                  width, height)
        )

    def _read_device_intrinsics(self, profile) -> SimpleNamespace:
        try:
            color_profile = profile.get_stream(rs.stream.color).as_video_stream_profile()
            intr = color_profile.get_intrinsics()
            return make_camera_info(intr.fx, intr.fy, intr.ppx, intr.ppy,
                                    self.width, self.height)
        except Exception:  # pragma: no cover - hardware-dependent
            return make_camera_info(FALLBACK_FX, FALLBACK_FY, FALLBACK_CX, FALLBACK_CY,
                                    self.width, self.height)

    @property
    def camera_info(self) -> SimpleNamespace:
        return self._camera_info

    def get_frames(self):
        """Return ``(color_bgr_uint8, depth_float32_mm, camera_info)``."""
        frames = self.align.process(self.pipeline.wait_for_frames())
        color = np.asanyarray(frames.get_color_frame().get_data())  # (H,W,3) uint8 BGR
        depth = np.asanyarray(frames.get_depth_frame().get_data())  # (H,W) uint16 mm
        depth = depth.astype(np.float32)  # float32 mm, 0 == no reading
        return color, depth, self._camera_info

    def get_camera_data(self):
        """Drop-in for ``rs_ros.RealSenseROS.get_camera_data()``.

        Returns ``(header, color, camera_info, depth)``.
        """
        color, depth, info = self.get_frames()
        return info.header, color, info, depth

    def stop(self) -> None:
        self.pipeline.stop()


class MockRealSenseClient:
    """Hardware-free stand-in with the same surface, for tests and offline runs."""

    def __init__(
        self,
        color: np.ndarray | None = None,
        depth: np.ndarray | None = None,
        fx: float = FALLBACK_FX,
        fy: float = FALLBACK_FY,
        cx: float = FALLBACK_CX,
        cy: float = FALLBACK_CY,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
    ) -> None:
        self._color = (
            color if color is not None else np.zeros((height, width, 3), np.uint8)
        )
        # Default to a uniform 500 mm plane (a valid reading for pixel2World).
        self._depth = (
            depth if depth is not None else np.full((height, width), 500.0, np.float32)
        )
        self._camera_info = make_camera_info(fx, fy, cx, cy, width, height)

    @property
    def camera_info(self) -> SimpleNamespace:
        return self._camera_info

    def get_frames(self):
        return self._color, self._depth, self._camera_info

    def get_camera_data(self):
        color, depth, info = self.get_frames()
        return info.header, color, info, depth

    def stop(self) -> None:
        pass


def open_camera(mock: bool = False, **kwargs):
    """Factory: return a ``MockRealSenseClient`` (``mock=True`` or no pyrealsense2) else
    a live ``RealSenseClient``. Callers never import ``pyrealsense2`` directly."""
    if mock or not PYREALSENSE2_IMPORTED:
        mock_kwargs = {
            k: v for k, v in kwargs.items()
            if k in {"color", "depth", "fx", "fy", "cx", "cy", "width", "height"}
        }
        return MockRealSenseClient(**mock_kwargs)
    return RealSenseClient(**kwargs)
