# Packaging & install (Jetson, no-ROS)

Step 2 of the modernization. The package (`feeding_deployment`, src layout, Python
3.10) is installed into a **virtual environment on the Jetson host** — no Docker.
ROS1 is gone from packaging entirely; transport is the in-repo `multiprocess`
BaseManager RPC.

## Extras

| extra | gives you | notes |
|---|---|---|
| *(core)* | numpy, scipy, pyyaml, openai, matplotlib, multiprocess | enough to import the package + the LLM/transparency/preference paths |
| `sim` | headless pybullet simulator + pybullet-helpers + imageio | **no hardware, no GPU**; the smoke-test surface (build a scene from `wheelchair.yaml`) |
| `robot` | sim + planning stack (relational-structs, prpl-utils, tomsutils, gymnasium) + control (pin, ruckig) + device I/O (pyserial, pyaudio, paramiko, dynamixel-sdk, gTTS, playsound) + opencv | full on-robot runtime, minus the DL stacks |
| `camera` | pyrealsense2 | D435if; aarch64 wheel may need a librealsense source build + host udev rules |
| `arm` | protobuf==3.19.0 | Kortex SDK (`kortex_api`) is **not on PyPI** — install its wheel out-of-band |
| `perception` | DECA stack: scikit-image, yacs, kornia, open3d, face-alignment, pillow, tqdm, scikit-learn, opencv | DECA model source is vendored (step 6); needs torch from the env |
| `flair` | FLAIR food-acquisition DL: pytorch-lightning, segmentation-models-pytorch, scikit-learn, requests, opencv | needs torch/torchvision from the env; GroundingDINO/SAM/Depth-Anything load from local clones |
| `all` | robot + camera + arm + perception + flair | runtime everything (excludes `dev`) |
| `dev` | black, docformatter, isort, mypy, pylint, pytest, pytest-pylint | tooling / CI |

`preference_learning/` needs **no extra** — its only deps (numpy/matplotlib/openai)
are core. It is "optional" only in that nothing imports it by default.

## The PyTorch / OpenCV rule on Jetson

`torch`, `torchvision`, and CUDA OpenCV are **deliberately not pinned in any extra.**
On the Jetson Orin they ship as JetPack/NVIDIA wheels built for L4T r36.4 / CUDA 12.6
/ sm_87. Pinning them from PyPI would shadow the CUDA builds with CPU/x86 ones.

Create the venv so it inherits the system (JetPack) packages:

```bash
python3 -m venv --system-site-packages ~/fd-venv
source ~/fd-venv/bin/activate
pip install -U pip
pip install -e ".[all]"        # torch/torchvision/cv2 already satisfied by the system
```

On an x86 dev box, install a matching `torch`/`torchvision` first if you need the
`perception`/`flair` stacks.

## Dev / CI (x86, no hardware)

```bash
python3 -m venv ~/fd-dev && source ~/fd-dev/bin/activate
pip install -e ".[sim,dev]"
# lint/format/test entrypoints: run_ci_checks.sh, run_autoformat.sh
```

## Hardware drivers on the Jetson (verified on this host)

Both driver installs were verified empirically on the target (JetPack 6 / L4T r36.4 /
Python 3.10 / aarch64).

**Camera (`pyrealsense2`)** — an official aarch64/cp310 wheel is on PyPI, so the
`camera` extra installs directly:

```bash
pip install -e ".[camera]"        # pulls pyrealsense2 (aarch64 cp310 wheel)
```

Host prerequisites: udev rules (`99-realsense-libusb.rules`, usually already present)
and a real USB3 connection. The `RealSenseClient`
(`feeding_deployment.perception.realsense_client`) opens the D435if at 640x480, aligns
depth to color, and emits BGR uint8 + float32-mm depth + a `.K` intrinsics object;
`MockRealSenseClient` / `open_camera(mock=True)` give a hardware-free path for tests.

**Arm (`kortex_api`)** — pure-Python wheel, not on PyPI. The `arm` extra only pins the
protobuf/deprecated runtime deps; install the SDK out-of-band:

```bash
pip install -e ".[arm]"           # protobuf>=3.19,<3.21 + deprecated
curl -L -o kortex_api-2.6.0.post3-py3-none-any.whl \
  "https://artifactory.kinovaapps.com/artifactory/generic-public/kortex/API/2.6.0/kortex_api-2.6.0.post3-py3-none-any.whl"
pip install --no-deps kortex_api-2.6.0.post3-py3-none-any.whl
```

`--no-deps` is required: the wheel hard-pins `protobuf==3.5.1`, which is broken on
Python 3.10 (`collections.MutableMapping`); the `arm` extra's `protobuf>=3.19,<3.21`
is what actually works (stay `<3.21` — the old generated `_pb2` files break on 4.x).

The arm RPC (`ArmManager` BaseManager) is loopback by default on the Jetson
(`FD_ARM_RPC_HOST`, default `127.0.0.1`); the Kinova itself is reached over Kortex at
`192.168.1.10:10000`. For no-hardware bring-up / CI, run the FakeArm server
(`python -m feeding_deployment.control.robot_controller.fake_arm_server`) instead of
`arm_server.py` (which constructs `KinovaArm()` and connects to the real robot at import).

## Validation done

Editable install + `pip wheel` both succeed offline-of-hardware; the wheel carries
all 130 modules, 241 asset files (URDF/meshes/textures), and `simulation/configs/
wheelchair.yaml`. The no-hardware test suite (`tests/`) covers: package import,
ROS-free simulation + headless scene build, the RealSense client contract (mock +
`pixel2World`), and the arm RPC path (FakeArm server in a subprocess, e-stop latching)
-- all without the Kinova or a camera.
